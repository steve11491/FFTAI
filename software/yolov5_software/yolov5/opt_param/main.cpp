
#include "conv_params.h"
#include <cstdio>
#include <bitset>
#include <iostream>
#include "xil_io.h"

#define X_WriteReg(BaseAddress, RegOffset, Data) \
    Xil_Out32((BaseAddress) + (RegOffset), (u32)(Data))
#define X_ReadReg(BaseAddress, RegOffset) \
    Xil_In32((BaseAddress) + (RegOffset))

// 辅助函数：打印 32 位整数的二进制表示
void print_binary(const char *name, uint32_t value)
{
    std::cout << name << ": " << std::bitset<32>(value) << std::endl;
}

void set_conv_layer_params(uintptr_t axilite_base_addr, int layer_index)
{
    if (layer_index < 0 || layer_index >= NUM_CONV_LAYERS)
    {
        return; // Invalid layer index
    }

    uint32_t reg_value;

    // slv_reg1 to slv_reg6
    // assign imap_axi_R_BASE_ADDR   = slv_reg1[31:0];  //32
    // assign weight_axi_R_BASE_ADDR = slv_reg2[31:0];  //32
    // assign omap_axi_W_BASE_ADDR   = slv_reg3[31:0];  //32
    // assign bias_axi_R_BASE_ADDR   = slv_reg4[31:0];  //32

    // assign is_fft                 = slv_reg5[0];  //1
    // assign is_int16               = slv_reg5[1];  //1
    // assign relu_enable            = slv_reg5[2];  //1
    // assign use_quan_external      = slv_reg5[3];  //1
    // assign use_bias_external      = slv_reg5[4];  //1
    // assign bias_mode_external     = slv_reg5[5];  //1
    // assign concat_dim             = slv_reg5[7:6];  // 0:c,1:w,2:h //2

    // // slv_reg5[31:8]; reserve

    X_WriteReg(axilite_base_addr, 6 * 4, static_cast<uint32_t>(0));

    // Skip slv_reg1 to slv_reg6

    // slv_reg7: {31:24 Top_padding, 23:16 Bottom_padding, 15:8 Left_padding, 8:0 Right_padding};
    reg_value = static_cast<uint32_t>(conv_params[layer_index][0] |
                                      (conv_params[layer_index][1] << 8) |
                                      (conv_params[layer_index][2] << 16) |
                                      (conv_params[layer_index][3] << 24));
    X_WriteReg(axilite_base_addr, 7 * 4, reg_value);
    print_binary("slv_reg7 (padding_external)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][4] - 1) |
                                      ((conv_params[layer_index][5] - 1) << 8) |
                                      (conv_params[layer_index][6] << 16) |
                                      (conv_params[layer_index][7] << 24));
    X_WriteReg(axilite_base_addr, 8 * 4, reg_value);
    print_binary("slv_reg8 (total_len_r, total_len_s, stride_x, stride_y)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][8] |
                                      (conv_params[layer_index][9] << 8));
    X_WriteReg(axilite_base_addr, 9 * 4, reg_value);
    print_binary("slv_reg9 (dilation_x, dilation_y)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][10] |
                                      (conv_params[layer_index][11] << 16));
    X_WriteReg(axilite_base_addr, 10 * 4, reg_value);
    print_binary("slv_reg10 (zero_point_in, zero_point_out)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][12] << 8) |
                                      (conv_params[layer_index][13] << 24));
    X_WriteReg(axilite_base_addr, 11 * 4, reg_value);
    print_binary("slv_reg11 (scale, shift)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][14] - 1) |
                                      ((conv_params[layer_index][15] - 1) << 8) |
                                      ((conv_params[layer_index][16] - 1) << 16) |
                                      ((conv_params[layer_index][17] - 1) << 24));
    X_WriteReg(axilite_base_addr, 12 * 4, reg_value);
    print_binary("slv_reg12 (num_oc, num_ic, num_rs, num_ow)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][18] - 1) |
                                      ((conv_params[layer_index][19] - 1) << 8) |
                                      ((conv_params[layer_index][20] - 1) << 16) |
                                      ((conv_params[layer_index][21] - 1) << 24));
    X_WriteReg(axilite_base_addr, 13 * 4, reg_value);
    print_binary("slv_reg13 (num_oh, basic_oc, basic_ic, basic_rs)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][22] - 1) |
                                      ((conv_params[layer_index][23] - 1) << 8) |
                                      ((conv_params[layer_index][24] - 1) << 16) |
                                      ((conv_params[layer_index][25] - 1) << 24));
    X_WriteReg(axilite_base_addr, 14 * 4, reg_value);
    print_binary("slv_reg14 (basic_ow, basic_oh, remain_oc, remain_ic)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][26] - 1) |
                                      ((conv_params[layer_index][27] - 1) << 8) |
                                      ((conv_params[layer_index][28] - 1) << 16));
    X_WriteReg(axilite_base_addr, 15 * 4, reg_value);
    print_binary("slv_reg15 (remain_rs, remain_ow, remain_oh)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][29] - 1) |
                                      ((conv_params[layer_index][30] - 1) << 16));
    X_WriteReg(axilite_base_addr, 16 * 4, reg_value);
    print_binary("slv_reg16 (basic_iw, basic_ih)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][31] - 1) |
                                      ((conv_params[layer_index][32] - 1) << 16));
    X_WriteReg(axilite_base_addr, 17 * 4, reg_value);
    print_binary("slv_reg17 (basic_ow_sx, basic_oh_sy)", reg_value);

    reg_value = static_cast<uint32_t>((conv_params[layer_index][33] - 1) |
                                      ((conv_params[layer_index][34] - 1) << 16));
    X_WriteReg(axilite_base_addr, 18 * 4, reg_value);
    print_binary("slv_reg18 (remain_iw, remain_ih)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][35]);
    X_WriteReg(axilite_base_addr, 19 * 4, reg_value);
    print_binary("slv_reg19 (Aiciw)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][36]);
    X_WriteReg(axilite_base_addr, 20 * 4, reg_value);
    print_binary("slv_reg20 (Aic)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][37]);
    X_WriteReg(axilite_base_addr, 21 * 4, reg_value);
    print_binary("slv_reg21 (Wocic)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][38]);
    X_WriteReg(axilite_base_addr, 22 * 4, reg_value);
    print_binary("slv_reg22 (Woc)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][39]);
    X_WriteReg(axilite_base_addr, 23 * 4, reg_value);
    print_binary("slv_reg23 (Aocow)", reg_value);

    reg_value = static_cast<uint32_t>(conv_params[layer_index][40]);
    X_WriteReg(axilite_base_addr, 24 * 4, reg_value);
    print_binary("slv_reg24 (Aoc)", reg_value);
}

int main()
{
    uintptr_t axilite_base = 0x43C00000; // 替换为实际的基地址

    std::cout << "Setting parameters for conv layer 0:" << std::endl;
    set_conv_layer_params(axilite_base, 0);

    // 在这里添加启动加速器的代码

    std::cout << "\nSetting parameters for conv layer 1:" << std::endl;
    set_conv_layer_params(axilite_base, 1);

    // 在这里添加启动加速器的代码

    // ... 对其他层重复这个过程

    return 0;
}