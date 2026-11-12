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

module multi_channel_quan_relu_top_tb;
    reg clk;
    reg rstn;


    initial begin
        $dumpfile("multi_channel_quan_relu_top_tb.vcd");
        $dumpvars(0, multi_channel_quan_relu_top_tb);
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
    parameter CHANNEL_NUM = 4;
    parameter ACC_OUT_WIDTH = 40;
    parameter QUAN_IN_WIDTH = 32;
    parameter QUAN_OUT_WIDTH = 16;
    parameter SCALE_WIDTH = 16;
    parameter SHIFT_WIDTH = 4;

    // quan_scale_shift_round Inputs
    reg                             is_int16;
    reg                             quan_enable;
    reg                             relu_enable;
    reg        [   CHANNEL_NUM-1:0] quan_relu_enable_mask;
    reg        [   CHANNEL_NUM-1:0] in_valid;
    reg signed [ ACC_OUT_WIDTH-1:0] acc_out               [CHANNEL_NUM-1:0];
    reg        [   SCALE_WIDTH-1:0] scale;
    reg        [   SHIFT_WIDTH-1:0] shift;

    // multi_channel_quan_relu_top Outputs
    wire       [QUAN_OUT_WIDTH-1:0] quan_relu_out         [CHANNEL_NUM-1:0];
    wire       [   CHANNEL_NUM-1:0] quan_relu_out_valid;




    multi_channel_quan_relu_top #(
        .CHANNEL_NUM   (CHANNEL_NUM),
        .ACC_OUT_WIDTH (ACC_OUT_WIDTH),
        .QUAN_IN_WIDTH (QUAN_IN_WIDTH),
        .QUAN_OUT_WIDTH(QUAN_OUT_WIDTH),
        .SCALE_WIDTH   (SCALE_WIDTH),
        .SHIFT_WIDTH   (SHIFT_WIDTH)
    ) u_multi_channel_quan_relu_top (
        .clk                  (clk),
        .rstn                 (rstn),
        .is_int16             (is_int16),
        .quan_enable          (quan_enable),
        .relu_enable          (relu_enable),
        .quan_relu_enable_mask(quan_relu_enable_mask),
        .in_valid             (in_valid),
        .acc_out              (acc_out),
        .scale                (scale),
        .shift                (shift),

        .quan_relu_out      (quan_relu_out),
        .quan_relu_out_valid(quan_relu_out_valid)
    );
    parameter COL = 1;
    parameter ROW = 17;
    parameter LENGTH = COL * ROW;

    integer i, j, k;
    integer fid;
    // parameter WIDTH = ACC_OUT_WIDTH;
    reg signed [ACC_OUT_WIDTH-1:0] din_array_int16[0:LENGTH-1][CHANNEL_NUM-1:0];
    reg signed [ACC_OUT_WIDTH/2-1:0] din_array_int8_1[0:LENGTH-1][CHANNEL_NUM-1:0];
    reg signed [ACC_OUT_WIDTH/2-1:0] din_array_int8_2[0:LENGTH-1][CHANNEL_NUM-1:0];

    reg signed [ACC_OUT_WIDTH-1:0] din_array_int8_joint[0:LENGTH-1][CHANNEL_NUM-1:0];
    initial begin
        `read_2d_array_from_file(
            "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\python\\data\\quan_b1_int16.txt",
            ROW, CHANNEL_NUM, din_array_int16);
        `read_2d_array_from_file(
            "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\python\\data\\quan_b1_int8.txt",
            ROW, CHANNEL_NUM, din_array_int8_1);
        `read_2d_array_from_file(
            "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\python\\data\\quan_b2_int8.txt",
            ROW, CHANNEL_NUM, din_array_int8_2);

        #(T * 4)
            for (k = 0; k < CHANNEL_NUM; k = k + 1) begin
                for (i = 0; i < ROW; i = i + 1) begin
                    for (j = 0; j < COL; j = j + 1) begin
                        din_array_int8_joint[i*COL+j][k] = {
                            din_array_int8_2[i*COL+j][k][16-1:0],
                            din_array_int8_1[i*COL+j][k][16-1:0]
                        };
                    end
                end
            end
    end
    wire [ ACC_OUT_WIDTH/2-1:0] quan_pixel_in_int8_1 [CHANNEL_NUM-1:0];
    wire [ ACC_OUT_WIDTH/2-1:0] quan_pixel_in_int8_2 [CHANNEL_NUM-1:0];
    wire [QUAN_OUT_WIDTH/2-1:0] quan_pixel_out_int8_1[CHANNEL_NUM-1:0];
    wire [QUAN_OUT_WIDTH/2-1:0] quan_pixel_out_int8_2[CHANNEL_NUM-1:0];

    genvar ii;
    generate
        for (ii = 0; ii < CHANNEL_NUM; ii = ii + 1) begin
            assign quan_pixel_in_int8_1[ii] = acc_out[ii][ACC_OUT_WIDTH/2-1:0];
            assign quan_pixel_in_int8_2[ii] = acc_out[ii][ACC_OUT_WIDTH-1:ACC_OUT_WIDTH/2];
            assign quan_pixel_out_int8_1[ii] = quan_relu_out[ii][QUAN_OUT_WIDTH/2-1:0];
            assign quan_pixel_out_int8_2[ii] = quan_relu_out[ii][QUAN_OUT_WIDTH-1:QUAN_OUT_WIDTH/2];
        end
    endgenerate


    int length = LENGTH;
    int load_in_i;
    reg start;
    reg clear;
    reg en;
    initial begin
        quan_relu_enable_mask = 4'b0111;
        relu_enable = 1;
        load_in_i = 0;
        start = 0;
        quan_enable = 1;
        clear = 0;
        is_int16 = 0;
        scale = 16777;
        shift = 9;
        #(T * 8) start = 1;

        #(T * (LENGTH + 10)) clear = 1;
        // rstn = 0;
        #(T * 1) clear = 0;
        // rstn = 1;
        is_int16 = 1;


    end
    assign en = start & (load_in_i < (LENGTH));
    always @(posedge clk) begin
        if (~clear) begin
            if (en) begin
                in_valid <= {CHANNEL_NUM{1'b1}};
                load_in_i <= load_in_i + 1;
                acc_out <= is_int16 ? din_array_int16[load_in_i] : din_array_int8_joint[load_in_i];

            end else begin
                in_valid  <= {CHANNEL_NUM{1'b0}};
                load_in_i <= load_in_i;
            end
        end else begin
            in_valid  <= {CHANNEL_NUM{1'b0}};
            load_in_i <= 0;
        end
    end




endmodule
