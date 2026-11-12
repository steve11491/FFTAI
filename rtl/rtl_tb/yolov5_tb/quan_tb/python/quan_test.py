import math

import numpy as np


def frexp_int16(x):
    """
    将小数 x 分解成 int16 范围内的尾数和 0-15 范围内的指数。

    参数:
    x (float): 需要分解的小数,范围为 (-1, 1)。

    返回:
    signed int16, unsigned int4: 分解后的尾数和指数。
    """
    # 将小数 x 放缩到 [-1, 1) 的范围
    x_scaled = max(-1.0, min(x, 1.0 - 1e-6))

    # 计算指数值
    # print('log2:', math.log2(abs(x_scaled)))
    shift = math.ceil(abs((math.log2(abs(x_scaled))))) - 1
    # print('shift:', shift)
    if shift > 15:
        scale_int16 = round(x_scaled / (2 ** (-30)))
        shift = 15
    else:
        # 计算尾数值
        scale_int16 = round(x_scaled / (2 ** (-15 - shift)))

    return scale_int16, shift


def frexp_int8(x):
    """
    将小数 x 分解成 int8 范围内的尾数和 0-7 范围内的指数。

    参数:
    x (float): 需要分解的小数,范围为 (-1, 1)。

    返回:
    signed int8, unsigned int3: 分解后的尾数和指数。
    """
    # 将小数 x 放缩到 [-1, 1) 的范围
    x_scaled = max(-1.0, min(x, 1.0 - 1e-6))

    # 计算指数值
    # print('log2:', math.log2(abs(x_scaled)))
    shift = math.ceil(abs((math.log2(abs(x_scaled))))) - 1
    print('shift:', shift)
    if shift > 7:
        scale_int8 = round(x_scaled / (2 ** (-14)))
        shift = 7
    else:
        # 计算尾数值
        scale_int8 = round(x_scaled / (2 ** (-7 - shift)))

    return scale_int8, shift


def frexp_intn(x, n):
    """
    将小数 x 分解成 intn 范围内的尾数和 0-n-1 范围内的指数。

    参数:
    x (float): 需要分解的小数,范围为 (-1, 1)。

    返回:
    signed intn, unsigned int(log2(n): 分解后的尾数和指数。
    """
    # 将小数 x 放缩到 [-1, 1) 的范围
    x_scaled = max(-1.0, min(x, 1.0 - 1e-6))

    # 计算指数值
    # print('log2:', math.log2(abs(x_scaled)))
    shift = math.ceil(abs((math.log2(abs(x_scaled))))) - 1
    print('shift:', shift)
    if shift > (n - 1):
        scale_intn = round(x_scaled / (2 ** float(-2 * (n - 1))))
        shift = n - 1
    else:
        # 计算尾数值
        scale_intn = round(x_scaled / (2 ** float(-(n - 1) - shift)))

    return scale_intn, shift


scale_fp = np.array([[0.149067, 0.070190534, 0.149067],
                     [0.038221028, 0.016651422, 0.036140282],
                     [0.064950816, 0.038221028, 0.064018942],
                     [0.026704039, 0.015793303, 0.025353687],
                     [0.037864152, 0.026704039, 0.033250175],
                     [0.053179409, 0.037864152, 0.049592577],
                     [0.094022535, 0.027568145, 0.069631718]
                     ])

frexp_int8_fun = np.vectorize(frexp_int8)
frexp_int16_fun = np.vectorize(frexp_int16)
frexp_intn_fun = np.vectorize(frexp_intn)

scale1 = scale_fp[:, 1] / scale_fp[:, 0]
scale2 = scale_fp[:, 2] / scale_fp[:, 0]
scale_int81, shift1 = frexp_int8_fun(scale1)
print(scale_int81, shift1)
# scale_int82, shift2 = frexp_int8_fun(scale2)
# print(scale_int82, shift2)

scale_int161, shift161 = frexp_int16_fun(scale1)
print(scale_int161, shift161)
n = 7
scale_intn1, shiftn1 = frexp_intn_fun(scale1, n)
print(scale_int161, shift161)
x = np.round(np.linspace(-128, 127, 255))
x_quan_fp = x.reshape(255, 1) * scale1.reshape(1, 7)
x_quan_int8 = x.reshape(255, 1) * scale_int81.reshape(1, 7) * 2 ** (-7 - shift1.astype(float).reshape(1, 7))
x_quan_int16 = x.reshape(255, 1) * scale_int161.reshape(1, 7) * 2 ** (-15 - shift161.astype(float).reshape(1, 7))
x_quan_intn = x.reshape(255, 1) * scale_intn1.reshape(1, 7) * 2 ** (-(n - 1) - shiftn1.astype(float).reshape(1, 7))
print('np.max(np.abs(output_diff)):', np.max(np.abs(x_quan_int8 - x_quan_fp)))
print('np.max(np.abs(output_diff)):', np.max(np.abs(x_quan_int16 - x_quan_fp)))
print('np.max(np.abs(output_diffn)):', np.max(np.abs(x_quan_intn - x_quan_fp)))
