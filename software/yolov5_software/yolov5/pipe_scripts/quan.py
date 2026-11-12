import onnx
import onnxruntime
from onnxruntime.quantization import quantize_static
from onnxruntime.quantization.quant_utils import QuantType, QuantFormat
import cv2

model_file = "./model.onnx"
# 加载模型
model = onnx.load(model_file)
# 创建一个量化转换器
onnxruntime.quantization.quantize_dynamic(model_file, "./model_qu.onnx",weight_type=QuantType.QUInt8)
# # 进行静态量化
# quantized_model = converter.convert()
# # 保存量化后的模型
# onnx.save(quantized_model, 'quantized_model.onnx')