`timescale 1ns / 1ps
//==============================================================================
// quan_act_mc_selfcheck_tb — 16通道激活级自检 (RTL 改造② 集成验证)
// 阶段A: act_type=0 relu (含随机通道掩码 + zp) — 逐通道比对
// 阶段B: act_type=1 SiLU-LUT (LUT 广播加载, 随机掩码)
//==============================================================================
module quan_act_mc_selfcheck_tb;
    localparam T = 10, NCH = 16, NPT = 96;

    reg clk = 0, rstn = 0;
    always #(T/2) clk = ~clk;

    reg is_int16 = 0, quan_enable = 0, act_type = 0, lut_wen = 0;
    reg [8:0] lut_waddr = 0;
    reg signed [8:0] lut_wdata = 0;
    reg [15:0] zero_point = 0;
    reg [NCH-1:0] mask = 0, in_valid = 0;
    reg signed [15:0] scale = 0;
    reg [3:0] shift = 0;
    reg signed [39:0] acc [NCH-1:0];

    wire [19:0] out [NCH-1:0];
    wire [NCH-1:0] out_valid;

    multi_channel_quan_act_top #(
        .CHANNEL_NUM(NCH), .ACC_OUT_WIDTH(40), .QUAN_IN_WIDTH(32),
        .QUAN_OUT_WIDTH(16), .SCALE_WIDTH(16), .SHIFT_WIDTH(4),
        .ZERO_POINT_WIDTH(16), .LUT_AW(9)
    ) dut (
        .clk(clk), .rstn(rstn), .is_int16(is_int16),
        .quan_enable(quan_enable), .relu_enable(1'b1), .act_type(act_type),
        .lut_wen(lut_wen), .lut_waddr(lut_waddr), .lut_wdata(lut_wdata),
        .zero_point_out(zero_point), .quan_relu_enable_mask(mask),
        .in_valid(in_valid), .acc_out(acc), .scale(scale), .shift(shift),
        .quan_act_out(out), .quan_act_out_valid(out_valid)
    );

    localparam string DIR = "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\data_selfcheck_act_mc";
    int lut [0:511];
    int exp_q [NCH-1:0] [$];
    int pass_cnt = 0, fail_cnt = 0;

    task automatic load_lut;
        int fid;
        begin
            fid = $fopen({DIR, "\\mc_lut.txt"}, "r");
            if (!fid) $fatal(1, "无 mc_lut.txt");
            for (int i = 0; i < 512; i++) void'($fscanf(fid, "%d", lut[i]));
            $fclose(fid);
            for (int i = 0; i < 512; i++) begin
                @(posedge clk);
                lut_wen <= 1; lut_waddr <= i[8:0]; lut_wdata <= lut[i][8:0];
            end
            @(posedge clk); lut_wen <= 0;
            #(T*2);
        end
    endtask

    task automatic load_exp(string fn);
        int fid, ch, v;
        begin
            for (int c = 0; c < NCH; c++) exp_q[c].delete();
            fid = $fopen({DIR, "\\", fn}, "r");
            if (!fid) $fatal(1, "无 %s", fn);
            while ($fscanf(fid, "%d %d", ch, v) == 2) exp_q[ch].push_back(v);
            $fclose(fid);
        end
    endtask

    always @(posedge clk) begin
        for (int c = 0; c < NCH; c++) begin
            if (out_valid[c]) begin
                int got, exp_v;
                got = out[c]; exp_v = exp_q[c].pop_front();
                if (got !== exp_v) begin
                    fail_cnt++;
                    if (fail_cnt <= 10)
                        $display("[FAIL][ch%0d] 期望 %0d (0x%05h) 实测 %0d (0x%05h)", c, exp_v, exp_v, got, got);
                end else pass_cnt++;
            end
        end
    end

    // ---- ch0 流水线探针 ----
    wire dbg_ivt   = dut.in_valid_true[0];
    wire dbg_qiv   = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_acc_sat.quan_in_valid;
    wire dbg_mrv   = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.mul_round_valid;
    int dbg_n = 0;
    wire signed [39:0] dbg_acc0 = acc[0];
    wire signed [15:0] dbg_zp = zero_point;
    wire signed [15:0] dbg_sc = scale;
    wire [31:0] dbg_qin = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.quan_in;
    wire signed [16:0] dbg_mlo = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.mul_low_int8_round;
    wire signed [15:0] dbg_zpr = dut.quan_sat_act_ch[0].u_quan_sat_act.zero_point_reg;
    wire signed [8:0] dbg_alo = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.act_low_int8;
    wire dbg_aiv = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.act_int8_valid;
    wire dbg_av  = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.act_valid;
    wire signed [10:0] dbg_lozp = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.act_low_zp;
    wire [19:0] dbg_qaout = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.quan_act_out;
    wire [19:0] dbg_satout = dut.quan_sat_act_ch[0].u_quan_sat_act.quan_act_out;
    wire dbg_qaov = dut.quan_sat_act_ch[0].u_quan_sat_act.u_quan_act.quan_act_out_valid;
    always @(posedge clk) if (dbg_n < 16 && (in_valid[0] | dbg_qiv)) begin
        $display("[P] t=%0t iv=%b qiv=%b acc0=%h qin=%h zp=%0d out0=%h",
                 $time, in_valid[0], dbg_qiv, dbg_acc0, dbg_qin, dbg_zp, out[0]);
        dbg_n++;
    end

    // 单点驱动: 一拍 in_valid
    task automatic drive_point(string mask_s, int lo[NCH], int hi[NCH], int sc, int sh, int zp);
        begin
            @(posedge clk);
            in_valid <= {NCH{1'b1}};
            for (int c = 0; c < NCH; c++) begin
                mask[c] <= (mask_s.getc(c) == "1");
                acc[c] <= {hi[c][19:0], lo[c][19:0]};
            end
            scale <= sc[15:0]; shift <= sh[3:0]; zero_point <= zp[15:0];
            @(posedge clk);
            in_valid <= 0;
            repeat (8) @(posedge clk);   // 排空流水
        end
    endtask

    int f_stim, f_exp;
    int code, sc_i, sh_i, zp_i, lo_a[NCH], hi_a[NCH];
    string mask_s, rest_line;
    int n_stim;

    task automatic run_phase(string stim_fn, string exp_fn, int use_lut_mode, int with_zp);
        int lo, hi;
        string m;
        begin
            load_exp(exp_fn);
            act_type = use_lut_mode;
            f_stim = $fopen({DIR, "\\", stim_fn}, "r");
            if (!f_stim) $fatal(1, "无 %s", stim_fn);
            n_stim = 0;
            // 行格式: mask lo0 hi0 lo1 hi1 ... scale shift [zp]
            while ($fscanf(f_stim, "%s", m) == 1) begin
                for (int c = 0; c < NCH; c++) begin
                    void'($fscanf(f_stim, "%d %d", lo, hi));
                    lo_a[c] = lo; hi_a[c] = hi;
                end
                void'($fscanf(f_stim, "%d %d", sc_i, sh_i));
                zp_i = 0;
                if (with_zp) void'($fscanf(f_stim, "%d", zp_i));
                if (n_stim < 2)
                    $display("[DBG] pt%0d mask=%s sc=%0d sh=%0d zp=%0d lo0=%0d hi0=%0d lo15=%0d",
                             n_stim, m, sc_i, sh_i, zp_i, lo_a[0], hi_a[0], lo_a[15]);
                drive_point(m, lo_a, hi_a, sc_i, sh_i, zp_i);
                n_stim++;
            end
            $fclose(f_stim);
            $display("[TB] %s: %0d 点驱动完成 (pass=%0d fail=%0d)", stim_fn, n_stim, pass_cnt, fail_cnt);
        end
    endtask

    initial begin
        int fid;
        fid = $fopen({DIR, "\\mc_lut.txt"}, "r");
        if (!fid) $fatal(1, "数据目录不存在, 先跑 gen_quan_act_mc_stim.py");
        $fclose(fid);

        #(T*4) rstn = 1;
        #(T*2);
        quan_enable = 1;

        // 阶段A: relu
        run_phase("mc_stim_relu.txt", "mc_exp_relu.txt", 0, 1);
        #(T*20);

        // 阶段B: LUT 加载 + silu
        load_lut;
        run_phase("mc_stim_silu.txt", "mc_exp_silu.txt", 1, 0);
        #(T*40);

        $display("================================================");
        $display("[RTL改造②] multi_channel_quan_act_top 自检: PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        if (fail_cnt == 0) $display("[RTL改造②] ★ PASS — 16通道 bit-exact");
        else                $display("[RTL改造②] ✗ FAIL");
        $display("================================================");
        $finish;
    end

    initial begin
        #(T*20_000_000);
        $display("[TB] 超时! pass=%0d fail=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule
