

from utils import conv2d_matmul_total
import numpy as np


def channel_expansion(feature_map, kernel, stride=(1, 1), padding=(0, 0), dilation=(1, 1), zero_point_in=-128):
    """
    Perform channel expansion on the input feature map and kernel, considering dilation.

    Args:
    feature_map (np.array): Input feature map of shape (IC, IH, IW)
    kernel (np.array): Convolution kernel of shape (OC, IC, KH, KW)
    stride (tuple): Convolution stride (sy, sx)
    padding (tuple): Padding (pad_h, pad_w)
    dilation (tuple): Dilation rates (dh, dw)

    Returns:
    tuple: Expanded feature map and expanded kernel
    """
    IC, IH, IW = feature_map.shape
    OC, _, KH, KW = kernel.shape
    pad_h, pad_w = padding
    sy, sx = stride
    dh, dw = dilation
    # assert kw_expand <= KW and KW % kw_expand == 0, "check:kw_expand<=KW and KW%kw_expand==0"

    # Calculate output dimensions
    # OH = (IH + 2 * pad_h - dh * (KH - 1) - 1) // sy + 1
    OW = (IW + 2 * pad_w - dw * (KW - 1) - 1) // sx + 1

    # Pad the input feature map
    padded_feature_map = np.pad(
        feature_map, ((0, 0), (0, 0), (pad_w, pad_w)), mode='constant', constant_values=(zero_point_in, zero_point_in))

    print('OW:', OW)
    # print('OH:', OH)
    # Expand channels
    expanded_feature_map = np.zeros((IC*KW, IH, OW))
    for i in range(KW):
        expanded_feature_map[i*IC:(i+1)*IC, :,
                             :] = padded_feature_map[:, :, np.arange(OW)*sx + i*dw]

    # Reshape kernel to OC*(IC*KW)*KH*1
    expanded_kernel = kernel.transpose(0, 3, 1, 2).reshape(
        OC, IC*KW, KH, 1)

    return expanded_feature_map, expanded_kernel


# # Example usage
# if __name__ == "__main__":
#     # Example inputs
#     feature_map = np.random.rand(3, 5, 5)  # (IC, IH, IW)
#     kernel = np.random.rand(1, 3, 3, 3)  # (OC, IC, KH, KW)
#     stride = (2, 2)
#     padding = (2, 2)  # Add padding to maintain spatial dimensions

#     dilation = (2, 2)

#     # Perform channel expansion
#     expanded_feature_map, expanded_kernel = channel_expansion(
#         feature_map, kernel, stride, padding, dilation)
#     print("Original feature map :", feature_map)
#     print("Original kernel:", kernel)
#     print("Expanded feature map:", expanded_feature_map)
#     print("Expanded kernel:", expanded_kernel)
#     print("Original feature map shape:", feature_map.shape)
#     print("Original kernel shape:", kernel.shape)
#     print("Expanded feature map shape:", expanded_feature_map.shape)
#     print("Expanded kernel shape:", expanded_kernel.shape)


# 假设这个函数已经在其他地方定义


def verify_channel_expansion(feature_map, kernel, bias, stride=(1, 1), padding=(0, 0), dilation=(1, 1)):
    """
    验证通道扩展前后的卷积结果是否相同。

    Args:
    feature_map, kernel, bias: 原始输入
    stride, padding, dilation: 卷积参数
    kw_expand: 通道扩展参数

    Returns:
    bool: 结果是否相同
    float: 最大误差
    """

    zero_point_in = -128
    # 原始卷积
    original_output = conv2d_matmul_total(
        feature_map-zero_point_in, kernel, bias, padding, stride, dilation,
        basic_ow=10,
        basic_oh=10,
        basic_ic=8,
        basic_oc=32,
        basic_rs=9,
        block_ic=4,
        block_oc=4)

    # 通道扩展
    expanded_feature_map, expanded_kernel = channel_expansion(
        feature_map, kernel, stride, padding, dilation)
    print("Original feature map shape:", feature_map.shape)
    print("Original kernel shape:", kernel.shape)
    print("Expanded feature map shape:", expanded_feature_map.shape)
    print("Expanded kernel shape:", expanded_kernel.shape)
    # 使用扩展后的特征图和卷积核进行卷积
    # 注意：这里的stride和padding可能需要调整
    expanded_output = conv2d_matmul_total(expanded_feature_map-zero_point_in, expanded_kernel, bias,
                                          padding=(padding[0], 0),
                                          stride=(stride[0], 1),
                                          dilation=(dilation[0], 1),
                                          basic_ow=10,
                                          basic_oh=10,
                                          basic_ic=8,
                                          basic_oc=32,
                                          basic_rs=9,
                                          block_ic=4,
                                          block_oc=4)

    # 比较结果
    is_same = np.allclose(original_output, expanded_output, atol=1e-5)
    max_diff = np.max(np.abs(original_output - expanded_output))

    return is_same, max_diff


# 主程序
if __name__ == "__main__":
    # 示例输入
    # feature_map = np.random.rand(4, 32, 32)  # (IC, IH, IW)
    # kernel = np.random.rand(32, 4, 2, 2)  # (OC, IC, KH, KW)
    # bias = np.random.rand(32, 1, 1)  # (OC,)
    feature_map = np.random.randint(-128, 127, size=(
        4, 32, 32))
    kernel = np.random.randint(-128, 127, size=(
        32, 4, 2, 2))
    bias = np.random.randint(-128, 127, size=(
        32, 1, 1))

    stride = (2, 1)
    padding = (2, 1)
    dilation = (2, 3)

    # 验证结果
    is_same, max_diff = verify_channel_expansion(
        feature_map, kernel, bias, stride, padding, dilation)

    print(f"Results are {'the same' if is_same else 'different'}.")
    print(f"Maximum difference: {max_diff}")

    # 如果结果不同，可以进行更详细的分析
    if not is_same:
        print("Results are different. Further investigation may be needed.")
        # 这里可以添加更多的调试信息或分析代码
