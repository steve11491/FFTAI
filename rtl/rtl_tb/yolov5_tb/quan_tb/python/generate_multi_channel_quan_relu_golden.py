import numpy as np
import random
import math
np.random.seed(0)

path = "D:\\code\\test\\verilog\\ai_engine\\ai_engine\\rtl\\tb\\quan\\python\\data\\"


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
    shift = math.ceil(abs((math.log2(abs(x_scaled)))))-1
    # print('shift:', shift)
    if shift > 15:
        scale_int16 = round(x_scaled / (2 ** (-30)))
        shift = 15
    else:
        # 计算尾数值
        scale_int16 = round(x_scaled / (2 ** (-15 - shift)))

    return scale_int16, shift


def saturate_int16(x):
    """
    将 int32 整数 x 饱和截断到 int16 的范围内。

    参数:
    x (int): 需要被截断的 int32 整数。

    返回:
    int: 截断后的 int16 整数。
    """
    if x > 32767:
        return 32767
    elif x < -32768:
        return -32768
    else:
        return x


def saturate_int8(x):
    """
    将 int16 整数 x 饱和截断到 int8 的范围内。

    参数:
    x (int): 需要被截断的 int32 整数。

    返回:
    int: 截断后的 int16 整数。
    """
    if x > 127:
        return 127
    elif x < -128:
        return -128
    else:
        return x


def generate_multi_channel_quan_relu_golden():
    golden_list = ""
    golden_list_dec = ""
    size = (17, 4)
    scale_fp32 = 0.001
    scale_int16, shift = frexp_int16(scale_fp32)
    print('scale_int16, shift:', scale_int16, shift)
    # case for int8
    for _ in range(1):

        b1 = np.random.randint(-32768, 32767, size=size)
        b2 = np.random.randint(-32768, 32767, size=size)

        expected1_true = b1*scale_fp32
        expected2_true = b2*scale_fp32
        expected1_quan = (np.around(b1*scale_int16*(2**(-15-shift))))
        expected2_quan = (np.around(b2*scale_int16*(2**(-15-shift))))

        # expected1_quan = saturate_int8(expected1_quan)
        # expected2_quan = saturate_int8(expected2_quan)
        print(b1, expected1_quan)
        print(b2, expected2_quan)
        np.savetxt(path+"quan_b1_int8.txt", b1, fmt="%d")
        np.savetxt(path+"quan_b2_int8.txt", b2, fmt="%d")
        np.savetxt(path+"quan_expected1_int8.txt", expected1_quan, fmt="%d")
        np.savetxt(path+"quan_expected2_int8.txt", expected2_quan, fmt="%d")

    # case for int16
    for _ in range(1):

        b1 = np.random.randint(-10000000, 10000000, size=size)
        b1 = b1.astype(float)
        # b2 = np.random.randint(-2147483648, 2147483647, size=(10, 1))

        expected1_true = b1*scale_fp32
        # expected2_true = b2*scale_fp32
        print('b1,\n', b1)
        print('b1*scale_int16:\n', b1*scale_int16)
        print('b1*scale_int16*(2**(-15-shift)):\n',
              b1*scale_int16*(2**(-15-shift)))

        expected1_quan = (np.around(b1*scale_int16*(2**(-15-shift))))
        # expected2_quan = (np.around(b2*scale_int16*(2**(-15-shift))))

        # expected1_quan = saturate_int8(expected1_quan)
        # expected2_quan = saturate_int8(expected2_quan)
        print('expected1_quan:\n', expected1_quan)
        # print(b2, expected2_quan)
        np.savetxt(path+"quan_b1_int16.txt", b1, fmt="%d")
        np.savetxt(path+"quan_expected1_int16.txt", expected1_quan, fmt="%d")


if __name__ == "__main__":
    # generate_multi_channel_quan_relu_golden()
    # print(frexp_int16(2**(-30)))   # (16384, 15)
    print(frexp_int16(0.001))   # (3277, 14)
    # print(frexp_int16(-0.1))  # (-3277, 14)
