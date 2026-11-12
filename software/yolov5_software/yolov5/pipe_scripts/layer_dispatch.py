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
# 输入参数:
# Bi: 输入缓存容量
# Bo: 输出缓存容量
# Bw: 权重缓存容量
# input_size: 输入框图大小,[input_channel, H, L]
# weight_size: 权重大小,[out_channel, input_channel, kernel_w, kernel_h]
# output_size: 输出框图大小,[output_channel, R, C]
# stride: 步长大小
# dilation: 膨胀系数
# padding: 补添系数
# n: 计算pe阵列中row,col可以表示成2**n
######################################################
Bi = 16 * 1024
Bo = 16 * 1024
Bw = 2 * 1024
input_size = [3, 352, 352]
weight_size = [24, 3, 3, 3]
output_size = [24, 176, 176]
stride = 2
dilation = 1
padding = 1
Edram = 90  # 访问片外DRAM的单bit功耗，单位为PJ/bit
Ebuffer = 1  # 访问片内缓存的单bit功耗，单位为PJ/bit
freq = 2e+8  # 硬件系统的工作时钟频率，暂定为200MHz
n = 2
m = 2
pe_row = 2 ** n
pe_col = 2 ** m
#####################################################
# 最优解自变量
# Tn: 输入通道并行度
# Tm: 输出通道并行度
# Tr: 输出框图分块高度
# Tc: 输出框图分块长度
# Rs: 卷积乘加并行度
# remain_Tr: 剩余的分块高度
# remain_Tc: 剩余的分块宽度
#####################################################
Tn = 3
Tm = 4
Tr = 11
Tc = 11
Rs = 9

remain_Tr = output_size[1] % Tr
remain_Tc = output_size[2] % Tc

input_x = [Tn, Tm, Tr, Tc, Rs]


#####################################################
# 时间最优解函数
# cal_time:pe阵列计算时间
# memory_time: 访存时间
# cal_number: 当前卷积层计算总次数
#####################################################
def best_time_func(x):
    Th = (stride * x[2] + weight_size[2] * dilation) - 1
    Tl = (stride * x[3] + weight_size[3] * dilation) - 1

    cal_time = x[2] * x[3] * x[4] * math.ceil(x[1] / pe_col) * math.ceil(x[0] / pe_row)

    imap_memory_time = math.ceil(x[0] * Th * Tl / 4) * ((x[0] / 4) / (8 + x[0] / 4))
    weight_memory_time = math.ceil(x[1] * x[0] * x[4] / 4) * ((x[1] / 4) / (8 + x[1] / 4))
    omap_memory_time = math.ceil(x[1] * Tr * Tc / 4) * ((x[1] / 4) / (8 + x[1] / 4))

    max_time1 = max(imap_memory_time, cal_time)
    max_time2 = max(weight_memory_time, omap_memory_time)

    max_memory_time = max(max_time1, imap_memory_time)
    max_exe_time = max(max_time1, max_time2)

    for i in range(5):
        print("the x{} is {}".format(i, x[i]))

    cal_number = math.ceil(weight_size[2] * weight_size[3] / x[4]) * math.ceil(input_size[0] / x[0]) * math.ceil(
        output_size[0] / x[1]) * math.ceil(output_size[1] / x[2]) * math.ceil(output_size[2] / x[3])
    max_exe_time = max_memory_time + math.ceil(cal_number * max_exe_time) + omap_memory_time
    # x[1] = symbols("x[1]")
    # print(diff(max_exe_time, x[1]))
    print("the max_exe_time:", max_exe_time)
    return max_exe_time


print("the best time func:", best_time_func(input_x) / freq)


# 定义目标函数的梯度
# def func_deriv(x):
#     x[0] = symbols("x[0]")
#     jac_x0 = diff(best_time_func(x), x[0])
#     print(jac_x0)
#     return jac_x0


# print(func_deriv(input_x))


#####################################################
# 目标函数
# Mbuffer: 访问片上缓存的次数
# Mdram: 访问片外缓存的次数
# Energy: 硬件系统计算卷积层的功耗
# performance: 硬件系统计算卷积层的算力
#####################################################
def best_energy_func(x):
    #####################################################
    # 因变参数量
    # input_x: [Tn, Tm, Tr, Tc, Rs]
    # Ti: 当前卷积层的输入框图数据总量，单位为bit
    # To: 当前卷积层的输出框图数据总量, 单位为bit
    # Tw: 当前卷积层的权重数据总量, 单位为bit
    # H: 当前卷积层中输入框图扩展后高度
    # L: 当前卷积层中输入框图扩展后长度
    # pe_row: 计算pe阵列的row
    # pe_col: 计算pe阵列的col
    #####################################################
    Ti = (input_size[1] + padding) * (input_size[2] + padding) * input_size[0] * 8
    To = output_size[0] * output_size[1] * output_size[2] * 8
    Tw = weight_size[0] * weight_size[1] * weight_size[2] * 8
    Th = (stride * x[2] + weight_size[2] * dilation) - 1
    Tl = (stride * x[3] + weight_size[3] * dilation) - 1
    R = output_size[1]
    C = output_size[2]
    output_channel = output_size[2]
    input_channel = input_size[2]
    H = Th * R / x[2]
    L = Tl * C / x[3]
    #####################################################
    # 目标函数
    # Mbuffer: 访问片上缓存的次数
    # Mdram: 访问片外缓存的次数
    # Energy: 硬件系统计算卷积层的功耗
    # performance: 硬件系统计算卷积层的算力
    #####################################################

    Mbuffer = Ti + To * 2 * (math.ceil(input_channel / x[0]) - 1) + Tw * math.ceil(H / Th) * math.ceil(L / Tl)
    Mdram = Ti + To * 2 * (math.ceil(input_channel / x[0]) - 1) + Tw * math.ceil(H / Th) * math.ceil(L / Tl)

    Energy = (Mbuffer * Ebuffer + Mdram * Edram) / 1e+12  # 单位从PJ转成J
    performance = 2 * pe_col * pe_row * freq
    ppa = performance / Energy  # 硬件系统能效比
    return 1 / ppa


e = 1e-10  # 非常接近0的值
# fun = lambda x: (x[0] - 0.667) / (x[0] + x[1] + x[2] - 2)  # 约束函数
cons = (
    {'type': 'ineq', 'fun': lambda x: Bo / 2 - x[1] * x[2] * x[3]},  # Tm * Tr * Tc <= 1/2 * Bo
    {'type': 'ineq', 'fun': lambda x: Bw / 2 - x[4] * x[0] * x[1]},  # Tm * Tn * Rs <= 1/2 * Bw
    {'type': 'ineq', 'fun': lambda x: Bi / 2 - x[0] * ((stride * x[2] + weight_size[2] * dilation) - 1) * (
            (stride * x[3] + weight_size[3] * dilation) - 1)},
    {'type': 'ineq', 'fun': lambda x: input_size[0] - x[0]},
    {'type': 'ineq', 'fun': lambda x: x[0] - 1},
    {'type': 'ineq', 'fun': lambda x: output_size[0] - x[1]},
    {'type': 'ineq', 'fun': lambda x: x[1] - 1},
    {'type': 'ineq', 'fun': lambda x: x[2] - e},
    {'type': 'ineq', 'fun': lambda x: x[3] - e},
    {'type': 'ineq', 'fun': lambda x: x[4] - e},
    {'type': 'ineq', 'fun': lambda x: output_size[1] - x[2]},
    {'type': 'ineq', 'fun': lambda x: output_size[2] - x[3]},
    {'type': 'ineq', 'fun': lambda x: weight_size[2] * weight_size[3] - x[4]}
)
# x0 = np.array((1.0, 1.0, 1.0))  # 设置初始值
input_initial = np.array((input_size[0], output_size[0], output_size[1],output_size[2], weight_size[2] * weight_size[3]))

res = minimize(best_energy_func, input_initial, tol=1e-6, method='trust-constr',
               constraints=cons)  # method='trust-constr',
print('最优值：{} '.format(res.fun))
print('最优解：', res.x)
print('迭代终止是否成功：', res.success)
print('迭代终止原因：', res.message)
