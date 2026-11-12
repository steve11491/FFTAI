import onnx
import numpy as np
import pandas as pd
import math
from onnx import numpy_helper
import struct
import sys
from onnx import shape_inference
import logging
import onnxruntime
from collections import OrderedDict
import cv2
import torch


class Layer_extract:

    def __init__(self, model_path):
        self.model = onnx.load(model_path)
        self.onnx_weights = []

    def test_model_by_onnxruntime(self, img_array):
        logging.info("Test model by onnxruntime")

        input_shape = self.model.graph.input[0].type.tensor_type.shape.dim
        # print(input_shape)
        image_shape = [x.dim_value for x in input_shape]
        image_shape_new = []
        for x in image_shape:
            if x == 0:
                image_shape_new.append(1)
            else:
                image_shape_new.append(x)
        image_shape = image_shape_new
        # print(image_shape)
        # img_array = np.array(np.random.random(image_shape), dtype=np.float32)
        img = img_array
        # print("runtime of onnx \n")
        # print(img)
        for node in self.model.graph.node:
            for input in node.input:
                self.model.graph.output.extend([onnx.ValueInfoProto(name=input)])
        for node in self.model.graph.node:
            for output in node.output:
                self.model.graph.output.extend([onnx.ValueInfoProto(name=output)])
        ort_session = onnxruntime.InferenceSession(self.model.SerializeToString())
        ort_inputs = {}
        for i, input_ele in enumerate(ort_session.get_inputs()):
            ort_inputs[input_ele.name] = img

        outputs = [x.name for x in ort_session.get_outputs()]
        # print(outputs)
        ort_outs = ort_session.run(outputs, ort_inputs)
        ort_outs = OrderedDict(zip(outputs, ort_outs))
        logging.info("Test model by onnxruntime success")
        # del model_onnx.graph.output[:]
        # model_onnx.graph.output.extend(ort_outs)
        return ort_outs

    def get_onnx_weights(self, onnx_weights):
        for initializer in self.model.graph.initializer:
            onnx_weights[initializer.name] = numpy_helper.to_array(initializer)

    def extract_process(self):

        shape = onnx.shape_inference.infer_shapes(self.model)
        input_shape = self.model.graph.input[0].type.tensor_type.shape.dim
        image_shape = [x.dim_value for x in input_shape]
        random_img = np.random.rand(image_shape[0], image_shape[1], image_shape[2], image_shape[3])
        random_img = random_img.astype(np.float32)
        onnx_output = Layer_extract.test_model_by_onnxruntime(self, random_img)
        input_index = 0
        model_layer_attribute_list = []
        for node in shape.graph.node:
            if node.op_type != "DequantizeLinear" and node.op_type != "QuantizeLinear":
                print("the type of node:", node.op_type)
            conv_pool_layer_attribute = {}
            concat_layer_attribute = {}
            reshape_layer_attribute = {}
            transpose_layer_attribute = {}
            name = node.name
            op_tpye = node.op_type

            ################################Concat###############################################
            if op_tpye.find("Concat") != -1:
                concat_layer_attribute['op_type'] = op_tpye
                for attribute in node.attribute:
                    # print("the attribute name:", attribute)
                    if attribute.name == "axis":
                        concat_layer_attribute['axis'] = attribute.i
                input_index = 0
                for ins in node.input:  # input = [X,W,B]
                    ####################get the input map size####################
                    if ins.find("input") != -1:
                        concat_layer_attribute['input_channel'] = image_shape[1]
                        concat_layer_attribute['input_h'] = image_shape[2]
                        concat_layer_attribute['input_w'] = image_shape[3]
                    ####################get the kernel size####################
                    else:
                        for node_x in shape.graph.node:
                            if node_x.output[0] == ins:
                                if input_index == 0:
                                    concat_layer_attribute['input_channel0'] = onnx_output[node_x.input[0]].shape[1]
                                    concat_layer_attribute['input_h0'] = onnx_output[node_x.input[0]].shape[2]
                                    concat_layer_attribute['input_w0'] = onnx_output[node_x.input[0]].shape[3]
                                elif input_index == 1:
                                    concat_layer_attribute['input_channel1'] = onnx_output[node_x.input[0]].shape[1]
                                    concat_layer_attribute['input_h1'] = onnx_output[node_x.input[0]].shape[2]
                                    concat_layer_attribute['input_w1'] = onnx_output[node_x.input[0]].shape[3]
                    ######################input data index######################
                    if input_index == len(node.input):
                        input_index = 0
                    else:
                        input_index = input_index + 1
                for ons in node.output:
                    for node_y in shape.graph.node:
                        if node_y.input != [] and node_y.input[0] == ons:
                            # print(onnx_output[node_y.input[0]].shape)
                            concat_layer_attribute['output_channel'] = onnx_output[node_y.input[0]].shape[1]
                            concat_layer_attribute['output_h'] = onnx_output[node_y.input[0]].shape[2]
                            concat_layer_attribute['output_w'] = onnx_output[node_y.input[0]].shape[3]
                model_layer_attribute_list.append(concat_layer_attribute)

            #############################Reshape###############################################
            if op_tpye.find("Reshape") != -1:
                reshape_layer_attribute['op_type'] = op_tpye
                for ins in node.input:  # input = [X,W,B]
                    ####################get the input map size####################
                    if ins.find("input") != -1:
                        reshape_layer_attribute['input_channel'] = image_shape[1]
                        reshape_layer_attribute['input_h'] = image_shape[2]
                        reshape_layer_attribute['input_w'] = image_shape[3]
                    ####################get the kernel size####################
                    else:
                        for node_x in shape.graph.node:
                            if node_x.output[0] == ins:
                                # print("node_x.input[0]", node_x.input)
                                # print("the node_x", node_x)
                                if node_x.output != [] and len(onnx_output[node_x.output[0]].shape) == 3:
                                    reshape_layer_attribute['input_size{%d}' % 0] = onnx_output[node_x.output[0]].shape[
                                        0]
                                    reshape_layer_attribute['input_size{%d}' % 1] = onnx_output[node_x.output[0]].shape[
                                        1]
                                    reshape_layer_attribute['input_size{%d}' % 2] = onnx_output[node_x.output[0]].shape[
                                        2]
                                elif node_x.output != [] and len(onnx_output[node_x.output[0]].shape) == 4:
                                    reshape_layer_attribute['input_size{%d}' % 0] = onnx_output[node_x.output[0]].shape[
                                        0]
                                    reshape_layer_attribute['input_size{%d}' % 1] = onnx_output[node_x.output[0]].shape[
                                        1]
                                    reshape_layer_attribute['input_size{%d}' % 2] = onnx_output[node_x.output[0]].shape[
                                        2]
                                    reshape_layer_attribute['input_size{%d}' % 3] = onnx_output[node_x.output[0]].shape[
                                        3]
                                elif node_x.output != [] and len(onnx_output[node_x.output[0]].shape) == 5:
                                    reshape_layer_attribute['input_size{%d}' % 0] = onnx_output[node_x.output[0]].shape[
                                        0]
                                    reshape_layer_attribute['input_size{%d}' % 1] = onnx_output[node_x.output[0]].shape[
                                        1]
                                    reshape_layer_attribute['input_size{%d}' % 2] = onnx_output[node_x.output[0]].shape[
                                        2]
                                    reshape_layer_attribute['input_size{%d}' % 3] = onnx_output[node_x.output[0]].shape[
                                        3]
                                    reshape_layer_attribute['input_size{%d}' % 4] = onnx_output[node_x.output[0]].shape[
                                        4]
                                else:
                                    reshape_size = onnx_output[ins].size
                                    for size in range(reshape_size):
                                        reshape_layer_attribute['reshpae_size of{%d}' % size] = onnx_output[ins][
                                            size]
                    ######################input data index######################
                    if input_index == len(node.input):
                        input_index = 0
                    else:
                        input_index = input_index + 1

                for ons in node.output:
                    for node_y in shape.graph.node:
                        if node_y.input != [] and node_y.input[0] == ons:
                            # print("onnx_output[node_y.input[0]].shape", onnx_output[node_y.input[0]].shape)
                            if node_y.input != [] and len(onnx_output[node_y.input[0]].shape) == 3:
                                reshape_layer_attribute['output_size{%d}' % 0] = onnx_output[node_y.input[0]].shape[0]
                                reshape_layer_attribute['output_size{%d}' % 1] = onnx_output[node_y.input[0]].shape[1]
                                reshape_layer_attribute['output_size{%d}' % 2] = onnx_output[node_y.input[0]].shape[2]
                            elif node_y.input != [] and len(onnx_output[node_y.input[0]].shape) == 4:
                                reshape_layer_attribute['output_size{%d}' % 0] = onnx_output[node_y.input[0]].shape[0]
                                reshape_layer_attribute['output_size{%d}' % 1] = onnx_output[node_y.input[0]].shape[1]
                                reshape_layer_attribute['output_size{%d}' % 2] = onnx_output[node_y.input[0]].shape[2]
                                reshape_layer_attribute['output_size{%d}' % 3] = onnx_output[node_y.input[0]].shape[3]
                            elif node_y.input != [] and len(onnx_output[node_y.input[0]].shape) == 5:
                                reshape_layer_attribute['output_size{%d}' % 0] = onnx_output[node_y.input[0]].shape[0]
                                reshape_layer_attribute['output_size{%d}' % 1] = onnx_output[node_y.input[0]].shape[1]
                                reshape_layer_attribute['output_size{%d}' % 2] = onnx_output[node_y.input[0]].shape[2]
                                reshape_layer_attribute['output_size{%d}' % 3] = onnx_output[node_y.input[0]].shape[3]
                                reshape_layer_attribute['output_size{%d}' % 4] = onnx_output[node_y.input[0]].shape[4]

                model_layer_attribute_list.append(reshape_layer_attribute)

            #############################Transpose###############################################
            if op_tpye.find("Transpose") != -1:
                transpose_layer_attribute['op_type'] = op_tpye
                for attribute in node.attribute:
                    # print("the attribute name:",attribute.name)
                    if attribute.name == "perm":
                        concat_layer_attribute['perm'] = attribute.ints[0]

                input_index = 0
                for ins in node.input:  # input = [X,W,B]
                    if input_index == len(node.input):
                        input_index = 0
                        break
                    ####################get the input map size####################
                    if ins.find("input") != -1:
                        transpose_layer_attribute['input_channel'] = image_shape[1]
                        transpose_layer_attribute['input_h'] = image_shape[2]
                        transpose_layer_attribute['input_w'] = image_shape[3]
                    ####################get the kernel size####################
                    else:
                        for node_x in shape.graph.node:
                            if node_x.output != [] and node_x.output[0] == ins:
                                if node_x.output != [] and len(onnx_output[node_x.output[0]].shape) == 3:
                                    transpose_layer_attribute['input_size{%d}' % 0] = \
                                        onnx_output[node_x.output[0]].shape[0]
                                    transpose_layer_attribute['input_size{%d}' % 1] = \
                                        onnx_output[node_x.output[0]].shape[1]
                                    transpose_layer_attribute['input_size{%d}' % 2] = \
                                        onnx_output[node_x.output[0]].shape[2]
                                elif node_x.output != [] and len(onnx_output[node_x.output[0]].shape) == 4:
                                    transpose_layer_attribute['input_size{%d}' % 0] = \
                                        onnx_output[node_x.output[0]].shape[0]
                                    transpose_layer_attribute['input_size{%d}' % 1] = \
                                        onnx_output[node_x.output[0]].shape[1]
                                    transpose_layer_attribute['input_size{%d}' % 2] = \
                                        onnx_output[node_x.output[0]].shape[2]
                                    transpose_layer_attribute['input_size{%d}' % 3] = \
                                        onnx_output[node_x.output[0]].shape[3]
                                elif node_x.output != [] and len(onnx_output[node_x.output[0]].shape) == 5:
                                    transpose_layer_attribute['input_size{%d}' % 0] = \
                                        onnx_output[node_x.output[0]].shape[0]
                                    transpose_layer_attribute['input_size{%d}' % 1] = \
                                        onnx_output[node_x.output[0]].shape[1]
                                    transpose_layer_attribute['input_size{%d}' % 2] = \
                                        onnx_output[node_x.output[0]].shape[2]
                                    transpose_layer_attribute['input_size{%d}' % 3] = \
                                        onnx_output[node_x.output[0]].shape[3]
                                    transpose_layer_attribute['input_size{%d}' % 4] = \
                                        onnx_output[node_x.output[0]].shape[4]

                    ######################input data index######################
                    input_index = input_index + 1

                for ons in node.output:
                    for node_y in shape.graph.node:
                        if node_y.input != [] and node_y.input[0] == ons:
                            # print(onnx_output[node_y.input[0]].shape)
                            if len(onnx_output[node_y.input[0]].shape) == 3:
                                transpose_layer_attribute['output_size{%d}' % 0] = onnx_output[node_y.input[0]].shape[0]
                                transpose_layer_attribute['output_size{%d}' % 1] = onnx_output[node_y.input[0]].shape[1]
                                transpose_layer_attribute['output_size{%d}' % 2] = onnx_output[node_y.input[0]].shape[2]
                            elif len(onnx_output[node_y.input[0]].shape) == 4:
                                transpose_layer_attribute['output_size{%d}' % 0] = onnx_output[node_y.input[0]].shape[0]
                                transpose_layer_attribute['output_size{%d}' % 1] = onnx_output[node_y.input[0]].shape[1]
                                transpose_layer_attribute['output_size{%d}' % 2] = onnx_output[node_y.input[0]].shape[2]
                                transpose_layer_attribute['output_size{%d}' % 3] = onnx_output[node_y.input[0]].shape[3]
                            elif len(onnx_output[node_y.input[0]].shape) == 5:
                                transpose_layer_attribute['output_size{%d}' % 0] = onnx_output[node_y.input[0]].shape[0]
                                transpose_layer_attribute['output_size{%d}' % 1] = onnx_output[node_y.input[0]].shape[1]
                                transpose_layer_attribute['output_size{%d}' % 2] = onnx_output[node_y.input[0]].shape[2]
                                transpose_layer_attribute['output_size{%d}' % 3] = onnx_output[node_y.input[0]].shape[3]
                                transpose_layer_attribute['output_size{%d}' % 4] = onnx_output[node_y.input[0]].shape[4]

                model_layer_attribute_list.append(transpose_layer_attribute)

            #############################Conv and Pool###############################################
            if op_tpye.find("Conv") != -1 or op_tpye.find("MaxPool") != -1:
                # print(node.attribute)
                conv_pool_layer_attribute['op_type'] = op_tpye
                for attribute in node.attribute:
                    # print("the attribute name:",attribute.name)
                    if attribute.name == "strides":
                        conv_pool_layer_attribute['stride'] = attribute.ints[0]
                    elif attribute.name == "pads":
                        conv_pool_layer_attribute['padding'] = attribute.ints[0]
                    elif attribute.name == "dilations":
                        conv_pool_layer_attribute['dilation'] = attribute.ints[0]
                    elif attribute.name == "group":
                        conv_pool_layer_attribute['group'] = attribute.i
                input_index = 0
                for ins in node.input:  # input = [X,W,B]
                    ####################get the input map size####################
                    if ins.find("input") != -1:
                        conv_pool_layer_attribute['input_channel'] = image_shape[1]
                        conv_pool_layer_attribute['input_h'] = image_shape[2]
                        conv_pool_layer_attribute['input_w'] = image_shape[3]
                    ####################get the kernel size####################
                    else:
                        for node_x in shape.graph.node:
                            if node_x.output[0] == ins:
                                if input_index == 0:
                                    conv_pool_layer_attribute['input_channel'] = onnx_output[node_x.input[0]].shape[1]
                                    conv_pool_layer_attribute['input_h'] = onnx_output[node_x.input[0]].shape[2]
                                    conv_pool_layer_attribute['input_w'] = onnx_output[node_x.input[0]].shape[3]
                                elif input_index == 1:
                                    conv_pool_layer_attribute['kernel_size'] = onnx_output[node_x.input[0]].shape[3]
                    ######################input data index######################
                    if input_index == len(node.input):
                        input_index = 0
                    else:
                        input_index = input_index + 1

                for ons in node.output:
                    for node_y in shape.graph.node:
                        if node_y.input != [] and node_y.input[0] == ons:
                            # print(onnx_output[node_y.input[0]].shape)
                            conv_pool_layer_attribute['output_channel'] = onnx_output[node_y.input[0]].shape[1]
                            conv_pool_layer_attribute['output_h'] = onnx_output[node_y.input[0]].shape[2]
                            conv_pool_layer_attribute['output_w'] = onnx_output[node_y.input[0]].shape[3]
                model_layer_attribute_list.append(conv_pool_layer_attribute)
        return model_layer_attribute_list


if __name__ == '__main__':
    model_path = "model_quant.onnx"
    layer_extract = Layer_extract(model_path)
    layer_list = layer_extract.extract_process()
    para_list = []
    for i in range(len(layer_list)):
        conv_enable_flag = 0
        for key in layer_list[i].keys():
            result = layer_list[i][key]
            if result == 'Conv' and key == 'op_type':
                conv_enable_flag = 1
        if conv_enable_flag == 1:
            for key in layer_list[i].keys():
                result = layer_list[i][key]
                if key != 'op_type':
                    para = layer_list[i][key]
                    para_list.append(para)

    para_array = np.array(para_list)
    # para_array.tofile('param.bin', format="%d")
    # result = layer_list.items()
    print("conv parameter extract end!\n")
