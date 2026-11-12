`timescale 1ns / 1ps
//==============================================================================
// quan_scale_shift_round_selfcheck_tb — 自检 TB (Y2.1)
// 数据: gen_quan_stim.py 生成 (data_selfcheck/), 参考模型 = RTL 位级精确复刻
// 流程: int8 双通道全量 → int16 全量; mul_round_valid 握手逐点比对
// 判定: PASS=0 mismatch; 任一 mismatch 打印 (idx, 期望, 实测, scale/shift)
//==============================================================================
module quan_scale_shift_round_selfcheck_tb;
    localparam T = 10;              // 100 MHz
    localparam QUAN_IN_WIDTH = 32;
    localparam SCALE_WIDTH   = 16;
    localparam SHIFT_WIDTH   = 4;

    reg clk = 0, rstn = 0;
    always #(T/2) clk = ~clk;

    reg is_int16 = 0, quan_enable = 0, quan_in_valid = 0;
    reg signed [SCALE_WIDTH-1:0]   scale = 0;
    reg        [SHIFT_WIDTH-1:0]   shift = 0;
    reg        [QUAN_IN_WIDTH-1:0] quan_in = 0;

    wire signed [QUAN_IN_WIDTH/2:0] mul_low_int8_round, mul_high_int8_round;
    wire signed [QUAN_IN_WIDTH:0]   mul_int16_round;
    wire mul_round_valid;

    quan_scale_shift_round #(
        .QUAN_IN_WIDTH(QUAN_IN_WIDTH), .QUAN_OUT_WIDTH(16),
        .SCALE_WIDTH(SCALE_WIDTH),     .SHIFT_WIDTH(SHIFT_WIDTH)
    ) dut (
        .clk(clk), .rstn(rstn),
        .is_int16(is_int16), .quan_enable(quan_enable), .quan_in_valid(quan_in_valid),
        .scale(scale), .shift(shift), .quan_in(quan_in),
        .mul_low_int8_round(mul_low_int8_round), .mul_high_int8_round(mul_high_int8_round),
        .mul_int16_round(mul_int16_round), .mul_round_valid(mul_round_valid)
    );

    // ---- 数据文件 ----
    localparam string DATA_DIR = "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\data_selfcheck";
    localparam int MAXN = 4096;

    int n8, n16;
    int stim8_lo[MAXN], stim8_hi[MAXN], stim8_sc[MAXN], stim8_sh[MAXN];
    int exp8_lo[MAXN],  exp8_hi[MAXN];
    int stim16_acc[MAXN], stim16_sc[MAXN], stim16_sh[MAXN];
    int exp16_v[MAXN];

    int pass_cnt = 0, fail_cnt = 0;

    task automatic load_files;
        int fid, code;
        begin
            fid = $fopen({DATA_DIR, "\\stim_int8.txt"}, "r");
            if (!fid) begin $fatal(1, "无法打开 stim_int8.txt"); end
            n8 = 0;
            code = $fscanf(fid, "%d", stim8_lo[0]); // 占位防 warning
            void'($fseek(fid, 0, 0));
            while ($fscanf(fid, "%d %d %d %d",
                    stim8_lo[n8], stim8_hi[n8], stim8_sc[n8], stim8_sh[n8]) == 4)
                n8++;
            $fclose(fid);

            fid = $fopen({DATA_DIR, "\\exp_int8.txt"}, "r");
            n8 = 0;
            while ($fscanf(fid, "%d %d", exp8_lo[n8], exp8_hi[n8]) == 2) n8++;
            $fclose(fid);

            fid = $fopen({DATA_DIR, "\\stim_int16.txt"}, "r");
            if (!fid) begin $fatal(1, "无法打开 stim_int16.txt"); end
            n16 = 0;
            while ($fscanf(fid, "%d %d %d",
                    stim16_acc[n16], stim16_sc[n16], stim16_sh[n16]) == 3)
                n16++;
            $fclose(fid);

            fid = $fopen({DATA_DIR, "\\exp_int16.txt"}, "r");
            n16 = 0;
            while ($fscanf(fid, "%d", exp16_v[n16]) == 1) n16++;
            $fclose(fid);
            $display("[TB] 加载: int8 %0d 组, int16 %0d 组", n8, n16);
        end
    endtask

    // ---- 比对 ----
    int rptr8 = 0, rptr16 = 0;
    always @(posedge clk) begin
        if (mul_round_valid) begin
            if (!is_int16) begin
                if (mul_low_int8_round  !== exp8_lo[rptr8] ||
                    mul_high_int8_round !== exp8_hi[rptr8]) begin
                    $display("[FAIL][int8][%0d] in=(%0d,%0d) sc=%0d sh=%0d 期望(%0d,%0d) 实测(%0d,%0d)",
                        rptr8, stim8_lo[rptr8], stim8_hi[rptr8], stim8_sc[rptr8], stim8_sh[rptr8],
                        exp8_lo[rptr8], exp8_hi[rptr8], mul_low_int8_round, mul_high_int8_round);
                    fail_cnt++;
                end else pass_cnt++;
                rptr8++;
            end else begin
                if (mul_int16_round !== exp16_v[rptr16]) begin
                    $display("[FAIL][int16][%0d] acc=%0d sc=%0d sh=%0d 期望 %0d 实测 %0d",
                        rptr16, stim16_acc[rptr16], stim16_sc[rptr16], stim16_sh[rptr16],
                        exp16_v[rptr16], mul_int16_round);
                    fail_cnt++;
                end else pass_cnt++;
                rptr16++;
            end
        end
    end

    // ---- 主流程 ----
    initial begin
        load_files();
        #(T*4) rstn = 1;
        #(T*2);

        // 阶段1: int8 双通道
        is_int16 = 0; quan_enable = 1;
        for (int i = 0; i < n8; i++) begin
            @(posedge clk);
            quan_in_valid <= 1;
            scale    <= stim8_sc[i][SCALE_WIDTH-1:0];
            shift    <= stim8_sh[i][SHIFT_WIDTH-1:0];
            quan_in  <= {stim8_hi[i][15:0], stim8_lo[i][15:0]};
            @(posedge clk);
            quan_in_valid <= 0;
            wait (mul_round_valid === 1'b1);
            @(posedge clk);
        end

        // 阶段2: int16
        is_int16 = 1;
        for (int i = 0; i < n16; i++) begin
            @(posedge clk);
            quan_in_valid <= 1;
            scale    <= stim16_sc[i][SCALE_WIDTH-1:0];
            shift    <= stim16_sh[i][SHIFT_WIDTH-1:0];
            quan_in  <= stim16_acc[i][31:0];
            @(posedge clk);
            quan_in_valid <= 0;
            wait (mul_round_valid === 1'b1);
            @(posedge clk);
        end

        #(T*10);
        $display("================================================");
        $display("[Y2.1] quan_scale_shift_round 自检结果: PASS=%0d FAIL=%0d (int8 %0d + int16 %0d)",
                 pass_cnt, fail_cnt, n8, n16);
        if (fail_cnt == 0) $display("[Y2.1] ★ PASS — bit-exact");
        else               $display("[Y2.1] ✗ FAIL");
        $display("================================================");
        $finish;
    end

    // 看门狗
    initial begin
        #(T*2_000_000);
        $display("[TB] 超时! pass=%0d fail=%0d rptr8=%0d rptr16=%0d", pass_cnt, fail_cnt, rptr8, rptr16);
        $finish;
    end
endmodule
