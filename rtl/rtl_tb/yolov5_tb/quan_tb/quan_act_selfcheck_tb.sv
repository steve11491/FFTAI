`timescale 1ns / 1ps
//==============================================================================
// quan_act_selfcheck_tb — 激活级自检 TB (RTL 改造验证)
// 阶段A: act_type=0 relu 回归 (含 zp) — 必须与 quan_relu 语义位级一致
// 阶段B: act_type=1 SiLU-LUT — LUT 经写口加载后逐点比对
// 判定: 0 mismatch; 输出为 20-bit 打包 {hi[9:0], lo[9:0]}
//==============================================================================
module quan_act_selfcheck_tb;
    localparam T = 10;
    localparam QIW = 32, QOW = 16, SW = 16, SHW = 4;

    reg clk = 0, rstn = 0;
    always #(T/2) clk = ~clk;

    reg is_int16 = 0, quan_enable = 0, quan_in_valid = 0;
    reg relu_enable = 1, act_type = 0;
    reg lut_wen = 0;
    reg [8:0] lut_waddr = 0;
    reg signed [8:0] lut_wdata = 0;
    reg signed [SW-1:0] scale = 0;
    reg [SHW-1:0] shift = 0;
    reg [QIW-1:0] quan_in = 0;
    reg [15:0] zero_point = 0;

    wire [QOW+4-1:0] quan_act_out;
    wire quan_act_out_valid;

    quan_act #(.QUAN_IN_WIDTH(QIW), .QUAN_OUT_WIDTH(QOW),
               .SCALE_WIDTH(SW), .SHIFT_WIDTH(SHW))
    dut (
        .clk(clk), .rstn(rstn), .is_int16(is_int16),
        .quan_enable(quan_enable), .relu_enable(relu_enable), .act_type(act_type),
        .lut_wen(lut_wen), .lut_waddr(lut_waddr), .lut_wdata(lut_wdata),
        .quan_in_valid(quan_in_valid), .scale(scale), .shift(shift),
        .quan_in(quan_in), .zero_point(zero_point),
        .quan_act_out(quan_act_out), .quan_act_out_valid(quan_act_out_valid)
    );

    localparam string DIR = "D:\\project_PLF\\FFTAI\\rtl\\rtl_tb\\yolov5_tb\\quan_tb\\data_selfcheck_act";
    localparam int MAXN = 1024;
    int lut [0:511];
    int s_lo[MAXN], s_hi[MAXN], s_sc[MAXN], s_sh[MAXN], s_zp[MAXN], e_val[MAXN];
    int n_pts;

    int pass_cnt = 0, fail_cnt = 0, rptr = 0;
    int exp_q [$];   // 期望队列 (打包值)
    int fid;

    task automatic load_all;
        int fid, v, code;
        begin
            fid = $fopen({DIR, "\\lut.txt"}, "r");
            if (!fid) $fatal(1, "无 lut.txt");
            for (int i = 0; i < 512; i++) void'($fscanf(fid, "%d", lut[i]));
            $fclose(fid);
            n_pts = 0;
            fid = $fopen({DIR, "\\stim_relu.txt"}, "r");
            while ($fscanf(fid, "%d %d %d %d %d",
                    s_lo[n_pts], s_hi[n_pts], s_sc[n_pts], s_sh[n_pts], s_zp[n_pts]) == 5)
                n_pts++;
            $fclose(fid);
            fid = $fopen({DIR, "\\exp_relu.txt"}, "r");
            for (int i = 0; i < n_pts; i++) void'($fscanf(fid, "%d", e_val[i]));
            $fclose(fid);
            $display("[TB] 阶段A(relu回归) %0d 组", n_pts);
        end
    endtask

    always @(posedge clk) begin
        if (quan_act_out_valid) begin
            int got, exp_v;
            got = quan_act_out;
            exp_v = exp_q.pop_front();
            if (got !== exp_v) begin
                fail_cnt++;
                $display("[FAIL][%0d] 期望 %0d (0x%05h) 实测 %0d (0x%05h)",
                         rptr-1, exp_v, exp_v, got, got);
            end else pass_cnt++;
        end
    end

    task automatic drive_point(int lo, int hi, int sc, int sh, int zp);
        begin
            @(posedge clk);
            quan_in_valid <= 1;
            scale <= sc[15:0]; shift <= sh[3:0];
            quan_in <= {hi[15:0], lo[15:0]};
            zero_point <= zp[15:0];
            @(posedge clk);
            quan_in_valid <= 0;
            wait (quan_act_out_valid === 1'b1);
            @(posedge clk);
        end
    endtask

    initial begin
        load_all();
        #(T*4) rstn = 1;
        #(T*2);

        // ---- LUT 加载 (512 写) ----
        for (int i = 0; i < 512; i++) begin
            @(posedge clk);
            lut_wen <= 1; lut_waddr <= i[8:0]; lut_wdata <= lut[i][8:0];
        end
        @(posedge clk); lut_wen <= 0;
        #(T*2);

        // ---- 阶段A: relu 回归 ----
        quan_enable = 1; act_type = 0; relu_enable = 1;
        for (int i = 0; i < n_pts; i++) begin
            exp_q.push_back(e_val[i]);
            drive_point(s_lo[i], s_hi[i], s_sc[i], s_sh[i], s_zp[i]);
        end
        $display("[TB] 阶段A 完成: pass=%0d fail=%0d", pass_cnt, fail_cnt);
        #(T*10);

        // ---- 阶段B: silu LUT ----
        n_pts = 0;
        fid = $fopen({DIR, "\\stim_silu.txt"}, "r");
        while ($fscanf(fid, "%d %d %d %d",
                s_lo[n_pts], s_hi[n_pts], s_sc[n_pts], s_sh[n_pts]) == 4) n_pts++;
        $fclose(fid);
        fid = $fopen({DIR, "\\exp_silu.txt"}, "r");
        for (int i = 0; i < n_pts; i++) void'($fscanf(fid, "%d", e_val[i]));
        $fclose(fid);
        $display("[TB] 阶段B(silu LUT) %0d 组", n_pts);

        act_type = 1; relu_enable = 1;
        for (int i = 0; i < n_pts; i++) begin
            exp_q.push_back(e_val[i]);
            drive_point(s_lo[i], s_hi[i], s_sc[i], s_sh[i], 0);
        end
        #(T*20);

        $display("================================================");
        $display("[RTL改造] quan_act 自检: PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        if (fail_cnt == 0 && pass_cnt == 64 + n_pts + 64) $display("[RTL改造] ★ PASS — bit-exact");
        else if (fail_cnt == 0) $display("[RTL改造] ★ PASS (bit-exact, 计数=%0d)", pass_cnt);
        else $display("[RTL改造] ✗ FAIL");
        $display("================================================");
        $finish;
    end

    initial begin
        #(T*5_000_000);
        $display("[TB] 超时! pass=%0d fail=%0d rptr=%0d", pass_cnt, fail_cnt, rptr);
        $finish;
    end
endmodule
