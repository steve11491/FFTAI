//==============================================================================
// quan_sat_act — quan_sat_relu 的激活增强版 (YOLO26 迁移配套)
// 结构与 quan_sat_relu 完全一致 (acc 40b→32b 饱和 + 重量化激活级),
// 仅将 quan_relu 换为 quan_act: 新增 act_type (0=relu 兼容/1=LUT) 与 LUT 写口
//==============================================================================
module quan_sat_act #(
    parameter ACC_OUT_WIDTH   = 40,
    parameter QUAN_IN_WIDTH   = 32,
    parameter QUAN_OUT_WIDTH  = 16,
    parameter SCALE_WIDTH     = 16,
    parameter SHIFT_WIDTH     = 4,
    parameter ZERO_POINT_WIDTH= 16,
    parameter LUT_AW          = 9
) (
    input  wire clk,
    input  wire rstn,
    input  wire is_int16,
    input  wire quan_enable,
    input  wire relu_enable,
    input  wire act_type,                         // 0=relu 1=LUT
    input  wire lut_wen,
    input  wire [LUT_AW-1:0] lut_waddr,
    input  wire signed [LUT_AW-1:0] lut_wdata,
    input  wire [ZERO_POINT_WIDTH-1:0] zero_point,
    input  wire in_valid,
    input  wire [ACC_OUT_WIDTH-1:0] acc_out,
    input  wire [SCALE_WIDTH-1:0] scale,
    input  wire [SHIFT_WIDTH-1:0] shift,
    output logic [QUAN_OUT_WIDTH+4-1:0] quan_act_out,
    output logic quan_act_out_valid
);
    reg is_int16_reg;
    always @(posedge clk or negedge rstn) begin
        if (~rstn) is_int16_reg <= 0;
        else       is_int16_reg <= is_int16;
    end
    reg [ZERO_POINT_WIDTH-1:0] zero_point_reg;
    always @(posedge clk or negedge rstn) begin
        if (~rstn) zero_point_reg <= 0;
        else       zero_point_reg <= zero_point;
    end

    wire [QUAN_IN_WIDTH-1:0] quan_in;
    wire quan_in_valid;

    quan_acc_sat #(
        .ACC_OUT_WIDTH(ACC_OUT_WIDTH),
        .QUAN_IN_WIDTH(QUAN_IN_WIDTH)
    ) u_quan_acc_sat (
        .clk(clk), .rstn(rstn), .is_int16(is_int16_reg),
        .in_valid(in_valid), .acc_out(acc_out),
        .quan_in(quan_in), .quan_in_valid(quan_in_valid)
    );

    quan_act #(
        .QUAN_IN_WIDTH (QUAN_IN_WIDTH),
        .QUAN_OUT_WIDTH(QUAN_OUT_WIDTH),
        .SCALE_WIDTH   (SCALE_WIDTH),
        .SHIFT_WIDTH   (SHIFT_WIDTH),
        .ZERO_POINT_WIDTH(ZERO_POINT_WIDTH),
        .LUT_AW        (LUT_AW)
    ) u_quan_act (
        .clk(clk), .rstn(rstn), .is_int16(is_int16_reg),
        .quan_enable(quan_enable), .relu_enable(relu_enable), .act_type(act_type),
        .lut_wen(lut_wen), .lut_waddr(lut_waddr), .lut_wdata(lut_wdata),
        .quan_in_valid(quan_in_valid), .zero_point(zero_point_reg),
        .scale(scale), .shift(shift), .quan_in(quan_in),
        .quan_act_out(quan_act_out), .quan_act_out_valid(quan_act_out_valid)
    );
endmodule
