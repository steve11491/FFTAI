//==============================================================================
// multi_channel_quan_act_top — multi_channel_quan_relu_top 的激活增强版
// 16 通道 quan_sat_act 并行; act_type 广播; LUT 写口广播到全部通道 LUT
// (LUT 为层配置, 各通道同内容 — 写时全写, 读时各查各的)
// 其余接口/时序与 multi_channel_quan_relu_top 一致, 可直接换装
//==============================================================================
module multi_channel_quan_act_top #(
    parameter CHANNEL_NUM      = 16,
    parameter ACC_OUT_WIDTH    = 40,
    parameter QUAN_IN_WIDTH    = 32,
    parameter QUAN_OUT_WIDTH   = 16,
    parameter SCALE_WIDTH      = 16,
    parameter SHIFT_WIDTH      = 4,
    parameter ZERO_POINT_WIDTH = 16,
    parameter LUT_AW           = 9
) (
    input wire clk,
    input wire rstn,
    input wire is_int16,
    input wire quan_enable,
    input wire relu_enable,
    input wire act_type,                          // 0=relu 1=LUT
    input wire lut_wen,                           // 广播写: 全通道 LUT 同步加载
    input wire [LUT_AW-1:0] lut_waddr,
    input wire signed [LUT_AW-1:0] lut_wdata,
    input wire [ZERO_POINT_WIDTH-1:0] zero_point_out,
    input wire [CHANNEL_NUM-1:0] quan_relu_enable_mask,
    input wire [CHANNEL_NUM-1:0] in_valid,
    input wire [ACC_OUT_WIDTH-1:0] acc_out[CHANNEL_NUM-1:0],
    input wire [SCALE_WIDTH-1:0] scale,
    input wire [SHIFT_WIDTH-1:0] shift,
    output wire [QUAN_OUT_WIDTH+4-1:0] quan_act_out[CHANNEL_NUM-1:0],
    output wire [CHANNEL_NUM-1:0] quan_act_out_valid
);

    reg is_int16_reg;
    always @(posedge clk or negedge rstn) begin
        if (~rstn) is_int16_reg <= 0;
        else       is_int16_reg <= is_int16;
    end

    wire [CHANNEL_NUM-1:0] in_valid_true;
    assign in_valid_true = in_valid & quan_relu_enable_mask;

    genvar i;
    generate
        for (i = 0; i < CHANNEL_NUM; i = i + 1) begin : quan_sat_act_ch
            quan_sat_act #(
                .ACC_OUT_WIDTH   (ACC_OUT_WIDTH),
                .QUAN_IN_WIDTH   (QUAN_IN_WIDTH),
                .QUAN_OUT_WIDTH  (QUAN_OUT_WIDTH),
                .SCALE_WIDTH     (SCALE_WIDTH),
                .SHIFT_WIDTH     (SHIFT_WIDTH),
                .ZERO_POINT_WIDTH(ZERO_POINT_WIDTH),
                .LUT_AW          (LUT_AW)
            ) u_quan_sat_act (
                .clk(clk), .rstn(rstn), .is_int16(is_int16_reg),
                .quan_enable(quan_enable), .relu_enable(relu_enable),
                .act_type(act_type),
                .lut_wen(lut_wen), .lut_waddr(lut_waddr), .lut_wdata(lut_wdata),
                .zero_point(zero_point_out),
                .in_valid(in_valid_true[i]), .acc_out(acc_out[i]),
                .scale(scale), .shift(shift),
                .quan_act_out(quan_act_out[i]),
                .quan_act_out_valid(quan_act_out_valid[i])
            );
        end
    endgenerate
endmodule
