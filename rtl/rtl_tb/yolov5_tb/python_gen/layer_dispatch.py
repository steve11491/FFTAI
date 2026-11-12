############################################
# 卷积层调度器，通过输入每一卷积层的相关参数实现可重构的硬件数据流模式
# 从而实现硬件层面计算的最优解
############################################
from scipy.optimize import minimize
import numpy as np
import math
from sympy import diff
from sympy import symbols

######################################################
# 输入参数
######################################################
omap_buff_depth = 2 ** 11  # omap buff的深度
imap_buff_depath = 2 ** 11  # imap buff的深度
weight_buff_depth = 2 ** 11  # weight buff的深度

bus_width = 64  # 总线位宽
in_channels = 32  # 输入通道
input_height = 40  # 输入特征图高度
input_width = 40  # 输入特征图宽度
out_channels = 64  # 输出通道
kernel_height = 3  # 卷积核高度
kernel_width = 3  # 卷积核宽度
padding = (0, 0)  # (padding_y,padding_x)
left_padding = padding[1]
right_padding = padding[1]
top_padding = padding[0]
bottom_padding = padding[0]
stride = (1, 1)  # 步长
dilation = (1, 1)  # 扩张

output_width = (input_width + 2 * padding[1] - dilation[1] * (kernel_width - 1) - 1) // stride[1] + 1
output_height = (input_height + 2 * padding[0] - dilation[0] * (kernel_height - 1) - 1) // stride[0] + 1

Edram = 90  # 访问片外DRAM的byte功耗，单位为PJ/bit
Ebuffer = 1  # 访问片内缓存的byte功耗，单位为PJ/bit
freq = 2e+8  # 硬件系统的工作时钟频率，暂定为200MHz
n = 4
m = 4

block_ic = 2 ** n  # 硬件计算阵列的输入通道的并行度
block_oc = 2 ** m  # 硬件计算阵列的输出通道的并行度
#####################################################
# 决策变量
# basic_ic: 输入通道方向的分块大小
# basic_oc: 输出通道方向的分块大小
# basic_oh: 输出特征图高度方向的分块大小
# basic_ow: 输出特征图宽度方向的分块大小
# basic_rs: 卷积核大小方向的分块大小
#####################################################
basic_ic = 32
basic_oc = 32
basic_oh = 11
basic_ow = 11
basic_rs = 9
basic_iw = (basic_ow - 1) * stride[1] + (kernel_width - 1) * dilation[1] + 1  # 计算得到的输入特征图宽度方向的分块大小
basic_ih = (basic_oh - 1) * stride[0] + (kernel_height - 1) * dilation[0] + 1  # 计算得到的输入特征图高度方向的分块大小


#####################################################
# 总计算时间最优解函数
#####################################################
def best_time_func(basic_ic, basic_oc, basic_oh, basic_ow, basic_rs):
    num_ow = math.ceil(output_width / basic_ow)  # 输出特征图宽度方向分块个数
    num_oh = math.ceil(output_height / basic_oh)  # 输出特征图高度方向分块个数
    num_oc = math.ceil(out_channels / basic_oc)  # 输出通道方向分块个数
    num_ic = math.ceil(in_channels / basic_ic)  # 输入通道方向分块个数
    num_rs = math.ceil(kernel_height * kernel_width / basic_rs)  # 卷积核大小方向分块个数

    basic_iw = (basic_ow - 1) * stride[1] + (kernel_width - 1) * dilation[1] + 1  # 计算得到的输入特征图宽度方向的分块大小
    basic_ih = (basic_oh - 1) * stride[0] + (kernel_height - 1) * dilation[0] + 1  # 计算得到的输入特征图高度方向的分块大小

    cal_time = basic_ow * basic_oh * basic_rs * \
               math.ceil(basic_ic / block_ic) * math.ceil(basic_oc / block_oc)  # 计算一次内存循环的时钟周期
    load_imap_time = basic_iw * basic_ih * math.ceil(basic_ic / (bus_width / 8)) * (
            math.ceil(basic_ic / (bus_width / 8)) / (
            math.ceil(basic_ic / (bus_width / 8)) + 3))  # 加载输入特征图的时间（没有outstanding的情况，3是握手时间）
    load_weight_time = basic_ic * basic_rs * math.ceil(basic_oc / (bus_width / 8)) * (
            math.ceil(basic_oc / (bus_width / 8)) / (
            math.ceil(basic_oc / (bus_width / 8)) + 3))  # 加载权重的时间（没有outstanding的情况，3是握手时间）
    write_omap_time = basic_ow * basic_oh * math.ceil(basic_oc / (bus_width / 8)) * (
            math.ceil(basic_oc / (bus_width / 8)) / (
            math.ceil(basic_oc / (bus_width / 8)) + 6))  # 写回omap的时间（没有outstanding的情况，7是握手时间）

    max_load_time = max(load_imap_time, load_weight_time)  # 流水线启动的第一个阶段的时间，这一阶段无法开始计算
    max_exe_time = max(cal_time, load_imap_time, load_weight_time, write_omap_time)  # 每个阶段的执行时间

    cal_number = num_rs * num_ic * num_ow * num_oh * num_oc  # 计算内层循环的次数
    # 总计算时间为：流水线启动的第一个阶段时间(max_load_time) + cal_number个中间阶段时间 + 流水线最后完成写回最后一个omap的时间
    max_exe_time = max_load_time + cal_number * max_exe_time + write_omap_time

    # print("the max_exe_time:", max_exe_time)
    return max_exe_time  # 最小化


print("the best time func:", best_time_func(basic_ic, basic_oc, basic_oh, basic_ow, basic_rs) / freq)


# print(func_deriv(input_x))


#####################################################
# 目标函数（能效比）
# Energy: 硬件系统计算卷积层的功耗
# performance: 硬件系统计算卷积层的算力
# ppa: # 硬件系统能效比
#####################################################
def best_energy_func(basic_ic, basic_oc, basic_oh, basic_ow, basic_rs):
    num_ow = math.ceil(output_width / basic_ow)  # 输出特征图宽度方向分块个数
    num_oh = math.ceil(output_height / basic_oh)  # 输出特征图高度方向分块个数
    num_oc = math.ceil(out_channels / basic_oc)  # 输出通道方向分块个数
    num_ic = math.ceil(in_channels / basic_ic)  # 输入通道方向分块个数
    num_rs = math.ceil(kernel_height * kernel_width / basic_rs)  # 卷积核大小方向分块个数

    basic_iw = (basic_ow - 1) * stride[1] + (kernel_width - 1) * dilation[1] + 1  # 计算得到的输入特征图宽度方向的分块大小
    basic_ih = (basic_oh - 1) * stride[0] + (kernel_height - 1) * dilation[0] + 1  # 计算得到的输入特征图高度方向的分块大小

    load_imap_buffer_byte = basic_iw * basic_ih * basic_ic  # 从ddr读的imap bytes
    read_imap_buffer_byte = basic_ow * basic_oh * basic_rs * basic_ic * math.ceil(
        basic_oc / block_oc)  # 计算模块读取imap buff的bytes

    load_weight_buff_byte = basic_rs * basic_ic * basic_oc  # 从ddr读的weight bytes
    read_weight_buff_byte = basic_rs * basic_ic * basic_oc  # 计算模块读取weight buff的bytes

    load_bias_buff_byte = basic_oc * 2  # 从ddr读的bias bytes
    read_bias_buff_byte = basic_oc * 2  # 计算模块读取bias buff的bytes
    read_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3  # 读omap buff的byte
    write_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3  # 写omap buff的byte
    store_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3  # 写回ddr的byte

    cal_number = num_rs * num_ic * num_ow * num_oh * num_oc  # 计算内层循环的次数

    read_imap_buff_num = cal_number  # 计算模块加载imap buff的次数
    read_weight_buff_num = cal_number  # 计算模块加载weight buff的次数
    read_bias_buff_num = num_ow * num_oh * num_oc  # 计算模块加载bias buff的次数
    read_omap_buff_num = (num_rs * num_ic - 1) * num_ow * num_oh * num_oc  # 计算模块读bias buff的次数 （-1是因为第一次读bias buff）
    write_omap_buff_num = (num_rs * num_ic) * num_ow * num_oh * num_oc  # 计算模块写omap buff的次数

    # 从ddr加载imap的次数
    if num_ic == 0 and num_ow == 0 and num_oh == 0:
        load_imap_num = 1  # 如果缓存能存下所有特征图，则后续都不需要加载
    else:
        load_imap_num = num_ic * num_ow * num_oh * num_oc

    # 从ddr加载weight的次数
    if num_rs == 0 and num_ic == 0 and num_oc == 0:
        load_weight_num = 1  # (如果缓存存下所有权重，则后续都不需要加载)
    elif num_rs == 0 and num_ic == 0:
        load_weight_num = num_oc  # 如果缓存能存下输入通道ic_num分块的一整个cube，则同属于一个ic_num的不同wh分块的imap可以共用这个权重,
        # 只有当imap迭代到w和h最后的时候才发起下一次传输
    else:
        load_weight_num = num_rs * num_ic * num_ow * num_oh * num_oc

    load_bias_num = num_ow * num_oh * num_oc  # 从ddr加载bias的次数
    store_omap_num = num_ow * num_oh * num_oc  # 将omap从buff写回ddr的次数

    # 读写buff的总byte数(包括计算模型读写、从ddr写入buff、从buff读出到ddr的bytes)
    rw_buff_byte = read_imap_buff_num * read_imap_buffer_byte + \
                   read_weight_buff_num * read_weight_buff_byte + \
                   read_omap_buff_num * read_omap_buff_byte + \
                   read_bias_buff_num * read_bias_buff_byte + \
                   write_omap_buff_num * write_omap_buff_byte + \
                   load_imap_num * load_imap_buffer_byte + \
                   load_weight_num * load_weight_buff_byte + \
                   load_bias_num * load_bias_buff_byte + \
                   store_omap_num * store_omap_buff_byte

    # 读写ddr的总byte数(包括从ddr读到buff和从buff写回到ddr的bytes)
    rw_ddr_byte = load_imap_num * load_imap_buffer_byte + \
                  load_weight_num * load_weight_buff_byte + \
                  load_bias_num * load_bias_buff_byte + \
                  store_omap_num * store_omap_buff_byte

    #####################################################
    # 目标函数
    # Mbuffer: 访问片上缓存的次数
    # Mdram: 访问片外缓存的次数
    # Energy: 硬件系统计算卷积层的功耗
    # performance: 硬件系统计算卷积层的算力
    #####################################################

    Energy = (rw_buff_byte * Ebuffer + rw_ddr_byte * Edram) / 1e+12  # 单位从PJ转成J
    performance = 2 * block_ic * block_oc * 2 * freq  # GOPS性能，这里block_oc*2是因为int8,2倍效率
    ppa = performance / Energy  # 硬件系统能效比

    return -ppa  # 返回负值，这里是最大化，目标函数要最小化


# 输出omap buff容量约束：
basic_ow * basic_oh * math.ceil(basic_oc / (block_oc * 2)) < omap_buff_depth
# weight buff容量约束：
basic_ic * basic_rs * math.ceil(basic_oc / (block_oc * 2)) < weight_buff_depth
# imap buff容量约束：
basic_iw * basic_ih * math.ceil(basic_ic / (block_ic * 2)) < imap_buff_depath

# 变量范围约束
count_max = 256  # 硬件内部计数器的最大值
basic_ow、basic_oh、basic_rs、basic_oc、basic_ic都是整数
basic_oc、basic_ic是整数，并且是(bus_width / 8)
的倍数，其中bus_width = 64
0 < basic_ow < max(output_width, count_max)
0 < basic_oh < max(output_height, count_max)
0 < basic_iw < max(input_width, count_max)
0 < basic_ih < max(input_height, count_max)
0 < basic_rs < max(kernel_height * kernel_width, count_max)
0 < basic_oc < max(out_channels, count_max)
0 < basic_ic < max(in_channels, count_max)
