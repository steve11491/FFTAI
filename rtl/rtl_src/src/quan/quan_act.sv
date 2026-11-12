//==============================================================================
// quan_act — 通用激活级（quan_relu 的增强版，YOLO26 迁移配套）
//
// 在 quan_relu 的 requant→饱和→激活→+zp→打包 流水线上, 将 int8 双通道的
// 激活级从固定 relu 扩展为可选 LUT 查表 (act_type):
//   act_type = 0 : 原 quan_relu 语义 (relu_enable 门控的 max(0,·)), 行为位级兼容
//   act_type = 1 : LUT[sat + 256] — 512×9b 双份 LUT (低/高通道各一, 内容相同)
//                  适配 SiLU 等任意逐元素非线性: PS 按层预计算
//                  LUT[i] = sat9(round(silu((i-256)·s_in)/s_out)) 并经 lut_* 写口加载
//                  (zp 需求由 LUT 内容吸收, silu 层应配置 zero_point=0)
// int16 通路保持 relu_ff (LUT 不适用 17-bit 索引; 部署模型 int8, 仅约束 is_int16=0)
//
// 新增端口: act_type, lut_wen, lut_waddr[8:0], lut_wdata[8:0]
// 时序: 激活级 1 clk (与 relu_ff 相同), 总流水与 quan_relu 逐级对齐
//==============================================================================
module quan_act #(
    parameter QUAN_IN_WIDTH   = 32,
    parameter QUAN_OUT_WIDTH  = 16,
    parameter SCALE_WIDTH     = 16,
    parameter SHIFT_WIDTH     = 4,
    parameter ZERO_POINT_WIDTH= 16,
    parameter LUT_DEPTH       = 512,   // 9-bit 饱和值域全覆盖
    parameter LUT_AW          = 9
) (
    input  wire clk,
    input  wire rstn,
    input  wire is_int16,
    input  wire quan_enable,
    input  wire relu_enable,
    input  wire act_type,                        // 0=relu 1=lut
    // LUT 加载写口 (低/高通道 LUT 同步同写; 计算阶段应停止写)
    input  wire                  lut_wen,
    input  wire [LUT_AW-1:0]     lut_waddr,
    input  wire signed [LUT_AW-1:0] lut_wdata,
    input  wire quan_in_valid,
    input  wire [SCALE_WIDTH-1:0]     scale,
    input  wire [SHIFT_WIDTH-1:0]     shift,
    input  wire [QUAN_IN_WIDTH-1:0]   quan_in,
    input  wire [ZERO_POINT_WIDTH-1:0] zero_point,
    output logic [QUAN_OUT_WIDTH+4-1:0] quan_act_out,
    output logic quan_act_out_valid
);

    // ---------------- 重量化 (原样复用) ----------------
    logic signed [QUAN_IN_WIDTH/2:0] mul_low_int8_round;
    logic signed [QUAN_IN_WIDTH/2:0] mul_high_int8_round;
    logic signed [QUAN_IN_WIDTH:0]   mul_int16_round;
    logic mul_round_valid;

    quan_scale_shift_round #(
        .QUAN_IN_WIDTH (QUAN_IN_WIDTH),
        .QUAN_OUT_WIDTH(QUAN_OUT_WIDTH),
        .SCALE_WIDTH   (SCALE_WIDTH),
        .SHIFT_WIDTH   (SHIFT_WIDTH)
    ) u_quan_scale_shift_round (
        .clk(clk), .rstn(rstn),
        .is_int16(is_int16), .quan_enable(quan_enable), .quan_in_valid(quan_in_valid),
        .scale(scale), .shift(shift), .quan_in(quan_in),
        .mul_low_int8_round(mul_low_int8_round), .mul_high_int8_round(mul_high_int8_round),
        .mul_int16_round(mul_int16_round), .mul_round_valid(mul_round_valid)
    );

    // ---------------- 饱和 ----------------
    logic signed [QUAN_OUT_WIDTH/2:0] sat_low_int8;
    logic signed [QUAN_OUT_WIDTH/2:0] sat_high_int8;
    logic signed [QUAN_OUT_WIDTH:0]   sat_int16;

    data_sat_comb #(.DIN_WIDTH(QUAN_IN_WIDTH/2+1), .DOUT_WIDTH(QUAN_OUT_WIDTH/2+1))
    u_sat_low  (.din(mul_low_int8_round),  .dout(sat_low_int8));
    data_sat_comb #(.DIN_WIDTH(QUAN_IN_WIDTH/2+1), .DOUT_WIDTH(QUAN_OUT_WIDTH/2+1))
    u_sat_high (.din(mul_high_int8_round), .dout(sat_high_int8));
    data_sat_comb #(.DIN_WIDTH(QUAN_IN_WIDTH+1),   .DOUT_WIDTH(QUAN_OUT_WIDTH+1))
    u_sat_int16(.din(mul_int16_round),     .dout(sat_int16));

    // ---------------- LUT 存储 (双份, 同步写/同步读) ----------------
    logic signed [LUT_AW-1:0] lut_low_mem  [0:LUT_DEPTH-1];
    logic signed [LUT_AW-1:0] lut_high_mem [0:LUT_DEPTH-1];

    always @(posedge clk) begin
        if (lut_wen) begin
            lut_low_mem[lut_waddr]  <= lut_wdata;
            lut_high_mem[lut_waddr] <= lut_wdata;
        end
    end

    // ---------------- int8 激活级: relu 或 LUT (1 clk, 对齐 relu_ff) ----------------
    logic signed [QUAN_OUT_WIDTH/2:0] act_low_int8;
    logic signed [QUAN_OUT_WIDTH/2:0] act_high_int8;
    logic act_int8_valid;

    wire [LUT_AW-1:0] lut_addr_low  = sat_low_int8  + 9'sd256;
    wire [LUT_AW-1:0] lut_addr_high = sat_high_int8 + 9'sd256;

    always @(posedge clk) begin
        if (mul_round_valid) begin
            if (act_type) begin
                act_low_int8  <= lut_low_mem[lut_addr_low];
                act_high_int8 <= lut_high_mem[lut_addr_high];
            end else begin
                act_low_int8  <= (relu_enable && sat_low_int8[LUT_AW-1])  ? 0 : sat_low_int8;
                act_high_int8 <= (relu_enable && sat_high_int8[LUT_AW-1]) ? 0 : sat_high_int8;
            end
        end
    end

    always @(posedge clk or negedge rstn) begin
        if (~rstn) act_int8_valid <= 0;
        else       act_int8_valid <= mul_round_valid;
    end

    // ---------------- int16 激活级: 保持 relu_ff ----------------
    logic signed [QUAN_OUT_WIDTH:0] act_int16;
    logic act_int16_valid;

    relu_ff #(.WIDTH(QUAN_OUT_WIDTH+1)) u_relu_int16 (
        .clk(clk), .rstn(rstn), .relu_enable(relu_enable),
        .in_valid(mul_round_valid), .data_in(sat_int16),
        .dout(act_int16), .out_valid(act_int16_valid)
    );

    wire act_valid = is_int16 ? act_int16_valid : act_int8_valid;

    // ---------------- +zp 与打包 (原样) ----------------
    wire signed [QUAN_OUT_WIDTH/2+1:0] act_low_zp  = act_low_int8  + $signed(zero_point[ZERO_POINT_WIDTH/2-1:0]);
    wire signed [QUAN_OUT_WIDTH/2+1:0] act_high_zp = act_high_int8 + $signed(zero_point[ZERO_POINT_WIDTH/2-1:0]);
    wire signed [QUAN_OUT_WIDTH+1:0]   act_int16_zp = act_int16    + $signed(zero_point[ZERO_POINT_WIDTH-1:0]);

    always @(posedge clk) begin
        if (act_valid) begin
            if (is_int16) begin
                quan_act_out <= {{2{act_int16_zp[QUAN_OUT_WIDTH+1]}},
                                  act_int16_zp[QUAN_OUT_WIDTH+1:0]};
            end else begin
                quan_act_out <= {act_high_zp[QUAN_OUT_WIDTH/2+1:0],
                                 act_low_zp [QUAN_OUT_WIDTH/2+1:0]};
            end
        end
    end

    always @(posedge clk or negedge rstn) begin
        if (~rstn) quan_act_out_valid <= 0;
        else       quan_act_out_valid <= act_valid;
    end

endmodule
