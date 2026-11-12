`timescale 1ns / 1ps
`define read_2d_array_from_file(file_path, index1, index2, data) \
    fid = $fopen(file_path, "r"); \
    if (fid) begin \
        for (i = 0; i < index1; i++) begin \
        for (j = 0; j < index2; j++) begin \
            $fscanf(fid, "%d", data[i][j]); \
        //   $display("mat_data_in[%0d][%0d] is: %d", i, j, data[i][j]); \
        end \
        end \
        $fclose(fid); \
    end \
    else begin \
        $error("Failed to open file: %s", file_path); \
    end 

`define read_1d_array_from_file(file_path, index1, index2, data) \
    fid = $fopen(file_path, "r"); \
    if (fid) begin \
        for (i = 0; i < index1; i++) begin \
        for (j = 0; j < index2; j++) begin \
            $fscanf(fid, "%d", data[i*index2+j]); \
        //   $display("mat_data_in[%0d][%0d] is: %d", i, j, data[i][j]); \
        end \
        end \
        $fclose(fid); \
    end \
    else begin \
        $error("Failed to open file: %s", file_path); \
    end 

module quan_scale_shift_round_tb;
    reg clk;
    reg rstn;


    initial begin
        $dumpfile("quan_scale_shift_round_tb.vcd");
        $dumpvars(0, quan_scale_shift_round_tb);
    end

    localparam T = 10;  //100MHz
    //generate 100MHz clock
    initial begin
        clk = 0;
        forever clk = #(T / 2) ~clk;
    end
    //reset for the first half cycle
    initial begin
        rstn = 0;
        #(T * 1.6) rstn = 1;
    end
    initial begin
        #(T * (1000000)) $finish;
    end

    // quan_scale_shift_round Parameters
    parameter PERIOD = 10;
    parameter QUAN_IN_WIDTH = 32;
    parameter QUAN_OUT_WIDTH = 16;
    parameter SCALE_WIDTH = 16;
    parameter SHIFT_WIDTH = 4;

    // quan_scale_shift_round Inputs

    reg                               is_int16;
    reg                               quan_enable;
    reg                               quan_in_valid;
    reg signed  [    SCALE_WIDTH-1:0] scale;
    reg         [    SHIFT_WIDTH-1:0] shift;
    reg         [  QUAN_IN_WIDTH-1:0] quan_in;

    // quan_scale_shift_round Outputs
    wire signed [QUAN_IN_WIDTH/2-1:0] mul_low_int8_round;
    wire signed [QUAN_IN_WIDTH/2-1:0] mul_high_int8_round;
    wire signed [  QUAN_IN_WIDTH-1:0] mul_int16_round;
    wire                              mul_round_valid;




    quan_scale_shift_round #(
        .QUAN_IN_WIDTH (QUAN_IN_WIDTH),
        .QUAN_OUT_WIDTH(QUAN_OUT_WIDTH),
        .SCALE_WIDTH   (SCALE_WIDTH),
        .SHIFT_WIDTH   (SHIFT_WIDTH)
    ) u_quan_scale_shift_round (
        .clk          (clk),
        .rstn         (rstn),
        .is_int16     (is_int16),
        .quan_enable  (quan_enable),
        .quan_in_valid(quan_in_valid),
        .scale        (scale),
        .shift        (shift),
        .quan_in      (quan_in),

        .mul_low_int8_round (mul_low_int8_round),
        .mul_high_int8_round(mul_high_int8_round),
        .mul_int16_round    (mul_int16_round),
        .mul_round_valid    (mul_round_valid)
    );

    parameter COL = 1;
    parameter ROW = 2;
    parameter LENGTH = COL * ROW;

    integer i, j;
    integer fid;
    parameter WIDTH = 32;
    reg signed [WIDTH-1:0] din_array_int16[0:LENGTH-1];
    reg signed [WIDTH/2-1:0] din_array_int8_1[0:LENGTH-1];
    reg signed [WIDTH/2-1:0] din_array_int8_2[0:LENGTH-1];

    reg signed [WIDTH-1:0] din_array_int8_joint[0:LENGTH-1];
    initial begin
        `read_1d_array_from_file(
            "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\python\\data\\quan_b1_int16.txt",
            ROW, COL, din_array_int16);
        `read_1d_array_from_file(
            "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\python\\data\\quan_b1_int8.txt",
            ROW, COL, din_array_int8_1);
        `read_1d_array_from_file(
            "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\python\\data\\quan_b2_int8.txt",
            ROW, COL, din_array_int8_2);

        #(T * 4)

            for (i = 0; i < ROW; i = i + 1) begin
                for (j = 0; j < COL; j = j + 1) begin
                    din_array_int8_joint[i*COL+j] = {
                        din_array_int8_2[i*COL+j][16-1:0], din_array_int8_1[i*COL+j][16-1:0]
                    };
                end
            end
    end
    wire [WIDTH/2-1:0] quan_pixel_in_int8_1;
    wire [WIDTH/2-1:0] quan_pixel_in_int8_2;
    wire [WIDTH/2-1:0] quan_pixel_out_int8_1;
    wire [WIDTH/2-1:0] quan_pixel_out_int8_2;

    assign quan_pixel_in_int8_1  = quan_in[WIDTH/2-1:0];
    assign quan_pixel_in_int8_2  = quan_in[WIDTH-1:WIDTH/2];
    assign quan_pixel_out_int8_1 = quan_in[WIDTH/2-1:0];
    assign quan_pixel_out_int8_2 = quan_in[WIDTH-1:WIDTH/2];


    int length = LENGTH;
    int load_in_i;
    reg start;
    reg clear;
    reg en;
    initial begin
        load_in_i = 0;
        start = 0;
        quan_enable = 1;
        clear = 0;
        is_int16 = 0;
        scale = 16777;
        shift = 9;
        #(T * 8) start = 1;

        #(T * (LENGTH + 3)) clear = 1;
        // rstn = 0;
        #(T * 1) clear = 0;
        // rstn = 1;
        is_int16 = 1;


    end
    assign en = start & (load_in_i < (LENGTH));
    always @(posedge clk) begin
        if (~clear) begin
            if (en) begin
                quan_in_valid <= 1;
                load_in_i <= load_in_i + 1;
                quan_in <= is_int16 ? din_array_int16[load_in_i] : din_array_int8_joint[load_in_i];

            end else begin
                quan_in_valid <= 0;
                load_in_i <= load_in_i;
            end
        end else begin
            quan_in_valid <= 0;
            load_in_i <= 0;
        end
    end




endmodule
