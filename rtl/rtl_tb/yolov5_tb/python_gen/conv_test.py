import torch.nn as nn
import torch
import numpy as np
import math
import os
import cv2
from torch.nn import functional as F
from utils import *

np.random.seed(0)
model_src_path = "D:\\code\\test\\verilog\\ai_engine\\ai_engine\\rtl\\tb\\conv_data\\yolov5_whole\\infer_output\\"

path = "D:\\code\\test\\verilog\\ai_engine\\ai_engine\\rtl\\tb\\conv_data\\model_data_export_signed\\model0_conv_channel_expan_param2\\"

input_tensor_golden_int8 = np.load(
    model_src_path + "input.1_QuantizeLinear_Output.npy").astype(float)
# input_tensor_golden_int8 = output_pt_quan_int8
bias_golden_int8 = np.load(
    model_src_path + "model.model.0.conv.bias_quantized.npy").astype(float)
kernel_golden_int8 = np.load(
    model_src_path + "model.model.0.conv.weight_quantized.npy").astype(float)
output_quan_golden_int8 = np.load(
    model_src_path + "_model_model.0_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

Scale_weight = 0.11180746555328369
Scale_input = 0.003921568859368563
Scale_output = 0.28952258825302124

Scale_bias = 0.0004384606727398932

print("input_tensor_golden.shape:", input_tensor_golden_int8.shape)
print("kernel_golden.shape:", kernel_golden_int8.shape)
_, in_channels, input_height, input_width = input_tensor_golden_int8.shape
out_channels, _, kernel_height, kernel_width = kernel_golden_int8.shape

padding = (2, 2)
stride = (2, 2)
dilation = (1, 1)
zero_point_in = -128
zero_point_out = -128

input_tensor_pt_int8 = torch.tensor((input_tensor_golden_int8 - zero_point_in))
kernel_pt_int8 = torch.tensor(kernel_golden_int8)
bias_pt_int8 = torch.tensor(bias_golden_int8)
output_pt_int8 = F.conv2d(input_tensor_pt_int8, kernel_pt_int8, bias_pt_int8, dilation=dilation, stride=stride,
                          padding=padding)
output_pt_int8 = output_pt_int8.detach().numpy()
# output_pt_relu_int8 = relu_func(output_pt_int8)
output_pt_relu_int8 = output_pt_int8

scale_fp32 = Scale_input * Scale_weight / Scale_output
diff_scale = Scale_bias / Scale_output - scale_fp32
print(np.max(np.abs(diff_scale * bias_golden_int8)))

scale_int8, shift_int8 = frexp_int16(scale_fp32)
# output_pt_quan_round_int8 = np.around(
#     output_pt_relu_int8 * scale_int8 * (2 ** (-15 - shift_int8)))
# output_pt_quan_round_int8 = np.around(
#     output_pt_relu_int8 * scale_fp32)
output_pt_quan_round_int8 = output_pt_relu_int8 * scale_fp32
output_pt_quan_int8 = relu_func(output_pt_quan_round_int8) + zero_point_out

output_diff_int8 = output_pt_quan_int8 - output_quan_golden_int8
print('np.max(np.abs(output_pt_quan_round_int8)):',
      np.max(np.abs(output_pt_quan_round_int8)))
print('np.max(np.abs(output_pt_quan_int8)):',
      np.max(np.abs(output_pt_quan_int8)))
print('np.max(np.abs(output_diff_int8)):', np.max(np.abs(output_diff_int8)))

input_tensor_pt_fp32 = torch.tensor(Scale_input * (input_tensor_golden_int8 - zero_point_in))
kernel_pt_fp32 = torch.tensor(Scale_weight * kernel_golden_int8)
bias_pt_fp32 = torch.tensor(Scale_bias * bias_golden_int8)
output_pt_fp32 = F.conv2d(input_tensor_pt_fp32, kernel_pt_fp32, bias_pt_fp32, dilation=dilation, stride=stride,
                          padding=padding)
output_pt_fp32 = output_pt_fp32.detach().numpy()
output_pt_relu_fp32 = relu_func(output_pt_fp32)
# output_pt_quan_round_fp32 = np.around(
#     output_pt_relu_fp32 / Scale_output)
# output_pt_quan_round_fp32 = np.round(output_pt_relu_fp32 / Scale_output)
round_func = np.vectorize(round)
output_pt_quan_round_fp32 = round_func(output_pt_relu_fp32 / Scale_output)
output_pt_quan_fp32 = output_pt_quan_round_fp32 + zero_point_out
output_diff_fp32 = output_pt_quan_fp32 - output_quan_golden_int8


def find_abs_max_position(tensor):
    # 计算绝对值
    abs_tensor = np.abs(tensor)

    # 找到最大值的索引
    flat_index = np.argmax(abs_tensor)

    # 将展平的索引转换为多维索引
    position = np.unravel_index(flat_index, tensor.shape)

    return position


location = find_abs_max_position(output_diff_fp32)
print('np.max(np.abs(output_diff_fp32)):', np.max(np.abs(output_diff_fp32)))
print(location)
print(output_pt_quan_int8[location])
# 这里计算的是-118.500002670373，但是onnx把它舍入到-118，按照正常四舍五入应该是-119，导致了1的差异，可能是参数精度问题？
print('model0_conv done')
