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

path = "D:\\code\\test\\verilog\\ai_engine\\ai_engine\\rtl\\tb\\conv_data\\model_data_export\\model2_m_0_add\\"

input_tensor1_golden_int8 = np.load(
    model_src_path + "_model_model.2_cv1_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)
input_tensor2_golden_int8 = np.load(
    model_src_path + "_model_model.2_m_m.0_cv2_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

output_quan_golden_int8 = np.load(
    model_src_path + "_model_model.2_m_m.0_Add_output_0_QuantizeLinear_Output.npy").astype(float)

Scale1 = 0.07019053399562836
Scale2 = 0.1490669995546341
Scale3 = 0.1490669995546341

print("input_tensor1_golden_int8.shape:", input_tensor1_golden_int8.shape)
print("input_tensor2_golden_int8.shape:", input_tensor2_golden_int8.shape)

output_int8 = Scale1 / Scale3 * (input_tensor1_golden_int8 + 128) + Scale2 / Scale3 * (input_tensor2_golden_int8 + 128)

output_quan_int8 = np.around(output_int8) - 128

output_diff_int8 = output_quan_int8 - output_quan_golden_int8
print('output_diff_int8:', np.max(np.abs(output_diff_int8)))
print('add done')

concat_intput_left_golden_int8 = np.load(
    model_src_path + "_model_model.2_m_m.0_Add_output_0_QuantizeLinear_Output.npy").astype(float)
concat_intput_right_golden_int8 = np.load(
    model_src_path + "_model_model.2_cv2_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

concat_output_golden_int8 = np.load(
    model_src_path + "_model_model.2_Concat_output_0_QuantizeLinear_Output.npy").astype(float)

Scale1 = 0.1490669995546341
Scale2 = 0.1449805647134781
Scale3 = 0.1490669995546341

concat_output_int8 = np.concatenate(
    (Scale1 / Scale3 * (concat_intput_left_golden_int8 + 128),
     Scale2 / Scale3 * (concat_intput_right_golden_int8 + 128)),
    axis=1)

output_quan_int8 = np.around(concat_output_int8) - 128

output_diff_int8 = output_quan_int8 - concat_output_golden_int8
print('output_diff_int8:', np.max(np.abs(output_diff_int8)))
print('concat 2 done')

concat_intput_left_golden_int8 = np.load(
    model_src_path + "_model_model.11_Resize_output_0_QuantizeLinear_Output.npy").astype(float)
concat_intput_right_golden_int8 = np.load(
    model_src_path + "_model_model.6_cv3_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

concat_output_golden_int8 = np.load(
    model_src_path + "_model_model.12_Concat_output_0_QuantizeLinear_Output.npy").astype(float)

Scale1 = 0.03544434905052185
Scale2 = 0.04134075716137886
Scale3 = 0.04134075716137886

concat_output_int8 = np.concatenate(
    (Scale1 / Scale3 * (concat_intput_left_golden_int8 + 128),
     Scale2 / Scale3 * (concat_intput_right_golden_int8 + 128)
     ),
    axis=1)

output_quan_int8 = np.around(concat_output_int8) - 128

output_diff_int8 = output_quan_int8 - concat_output_golden_int8
print('output_diff_int8:', np.max(np.abs(output_diff_int8)))
print('concat 12 done')

##===========================================================================
concat_intput_left_golden_int8 = np.load(
    model_src_path + "_model_model.13_m_m.0_cv2_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)
concat_intput_right_golden_int8 = np.load(
    model_src_path + "_model_model.13_cv2_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

concat_output_golden_int8 = np.load(
    model_src_path + "_model_model.13_Concat_output_0_QuantizeLinear_Output.npy").astype(float)

Scale1 = 0.030947502702474594
Scale2 = 0.028737127780914307
Scale3 = 0.030947502702474594

concat_output_int8 = np.concatenate(
    (Scale1 / Scale3 * (concat_intput_left_golden_int8 + 128),
     Scale2 / Scale3 * (concat_intput_right_golden_int8 + 128)),
    axis=1)

output_quan_int8 = np.around(concat_output_int8) - 128

output_diff_int8 = output_quan_int8 - concat_output_golden_int8
print('output_diff_int8:', np.max(np.abs(output_diff_int8)))
print('concat 13 done')

##===========================================================================
concat_intput_left_golden_int8 = np.load(
    model_src_path + "_model_model.15_Resize_output_0_QuantizeLinear_Output.npy").astype(float)
concat_intput_right_golden_int8 = np.load(
    model_src_path + "_model_model.4_cv3_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

concat_output_golden_int8 = np.load(
    model_src_path + "_model_model.16_Concat_output_0_QuantizeLinear_Output.npy").astype(float)

Scale1 = 0.02430347166955471
Scale2 = 0.052849892526865005
Scale3 = 0.052849892526865005

concat_output_int8 = np.concatenate(
    (Scale1 / Scale3 * (concat_intput_left_golden_int8 + 128),
     Scale2 / Scale3 * (concat_intput_right_golden_int8 + 128)),
    axis=1)

output_quan_int8 = np.around(concat_output_int8) - 128

output_diff_int8 = output_quan_int8 - concat_output_golden_int8
print('output_diff_int8:', np.max(np.abs(output_diff_int8)))
print('concat 16  done')

##=========================================
concat_intput_left_golden_int8 = np.load(
    model_src_path + "_model_model.18_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)
concat_intput_right_golden_int8 = np.load(
    model_src_path + "_model_model.14_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

concat_output_golden_int8 = np.load(
    model_src_path + "_model_model.19_Concat_output_0_QuantizeLinear_Output.npy").astype(float)

Scale1 = 0.024614347144961357
Scale2 = 0.02430347166955471
Scale3 = 0.024614347144961357

concat_output_int8 = np.concatenate(
    (Scale1 / Scale3 * (concat_intput_left_golden_int8 + 128),
     Scale2 / Scale3 * (concat_intput_right_golden_int8 + 128)),
    axis=1)

output_quan_int8 = np.around(concat_output_int8) - 128

output_diff_int8 = output_quan_int8 - concat_output_golden_int8
print('output_diff_int8:', np.max(np.abs(output_diff_int8)))
print('concat 19 done')

##===========================================
concat_intput_left_golden_int8 = np.load(
    model_src_path + "_model_model.21_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)
concat_intput_right_golden_int8 = np.load(
    model_src_path + "_model_model.10_act_Relu_output_0_QuantizeLinear_Output.npy").astype(float)

concat_output_golden_int8 = np.load(
    model_src_path + "_model_model.22_Concat_output_0_QuantizeLinear_Output.npy").astype(float)

Scale1 = 0.033753443509340286
Scale2 = 0.03544434905052185
Scale3 = 0.03544434905052185

concat_output_int8 = np.concatenate(
    (Scale1 / Scale3 * (concat_intput_left_golden_int8 + 128),
     Scale2 / Scale3 * (concat_intput_right_golden_int8 + 128)),
    axis=1)

output_quan_int8 = np.around(concat_output_int8) - 128

output_diff_int8 = output_quan_int8 - concat_output_golden_int8
print('output_diff_int8:', np.max(np.abs(output_diff_int8)))
print('concat 22 done')
