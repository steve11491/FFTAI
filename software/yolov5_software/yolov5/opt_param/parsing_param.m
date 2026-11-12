% 读取 CSV 文件
data = readtable('node_info_with_optimal_params.csv');

% 创建输出表格
output_table = table();
bus_width=64
% 遍历每一行数据
i=0;
for k = 1:height(data)
    row = data(k, :);
    
    % 只处理卷积层
    if strcmp(row.op_type{1}, 'Conv')
        i=i+1;
        % 解析输入参数
        input_shape_str = extractBetween(row.input_shape_0{1}, '[', ']');
        input_shape = str2num(input_shape_str{1});
        
        output_shape_str = extractBetween(row.output_shape{1}, '[', ']');
        output_shape = str2num(output_shape_str{1});
        kernel_shape = str2num(row.kernel_shape{1});
        pads = str2num(row.pads{1});
        strides = str2num(row.strides{1});
        dilations = str2num(row.dilations{1});
        
        in_channels = input_shape(2);
        input_height = input_shape(3);
        input_width = input_shape(4);
        kernel_height = kernel_shape(1);
        kernel_width = kernel_shape(2);
        
        % 对第一层进行输入通道扩展
        if k == 1 && in_channels < 8
            in_channels = ceil(in_channels * kernel_width / (bus_width/8)) * (bus_width/8);
            input_width = floor((input_width + 2 * pads(2) - dilations(2) * (kernel_width - 1) - 1) / strides(2)) + 1;
            kernel_width = 1;
            pads(2) = 0;
            pads(4) = 0;
            strides(2) = 1;
            dilations(2) = 1;
        end
        
        % 重新计算输出尺寸
        output_width = floor((input_width + pads(2) + pads(4) - dilations(2)*(kernel_width-1) - 1) / strides(2)) + 1;
        output_height = floor((input_height + pads(1) + pads(3) - dilations(1)*(kernel_height-1) - 1) / strides(1)) + 1;
        
        % 计算 scale 和 shift
        x = row.input_scale_0 * row.weight_scale / row.output_scale;
        [scale, shift] = frexp_int16(x);
        
        % 填充输出表格
        output_table.name{i} = row.name{1};
        output_table.right_padding(i) = pads(4);
        output_table.left_padding(i) = pads(2);
        output_table.bottom_padding(i) = pads(3);
        output_table.top_padding(i) = pads(1);
        output_table.kernel_height(i) = kernel_height;
        output_table.kernel_width(i) = kernel_width;
        output_table.stride_x(i) = strides(2);
        output_table.stride_y(i) = strides(1);
        output_table.dilation_x(i) = dilations(2);
        output_table.dilation_y(i) = dilations(1);
        output_table.zero_point_in(i) = row.input_zero_point_0;
        output_table.zero_point_out(i) = row.output_zero_point;
        output_table.scale(i) = scale;
        output_table.shift(i) = shift;
        output_table.num_oc(i) = ceil(output_shape(2) / row.optimal_basic_oc);
        output_table.num_ic(i) = ceil(in_channels / row.optimal_basic_ic);
        output_table.num_rs(i) = ceil(kernel_height * kernel_width / row.optimal_basic_rs);
        output_table.num_ow(i) = ceil(output_width / row.optimal_basic_ow);
        output_table.num_oh(i) = ceil(output_height / row.optimal_basic_oh);
        output_table.basic_oc(i) = row.optimal_basic_oc;
        output_table.basic_ic(i) = row.optimal_basic_ic;
        output_table.basic_rs(i) = row.optimal_basic_rs;
        output_table.basic_ow(i) = row.optimal_basic_ow;
        output_table.basic_oh(i) = row.optimal_basic_oh;
        
        % 修正 remain 的计算逻辑
        output_table.remain_ow(i) = ifthenelse(mod(output_width, row.optimal_basic_ow) == 0, row.optimal_basic_ow, mod(output_width, row.optimal_basic_ow));
        output_table.remain_oh(i) = ifthenelse(mod(output_height, row.optimal_basic_oh) == 0, row.optimal_basic_oh, mod(output_height, row.optimal_basic_oh));
        output_table.remain_oc(i) = ifthenelse(mod(output_shape(2), row.optimal_basic_oc) == 0, row.optimal_basic_oc, mod(output_shape(2), row.optimal_basic_oc));
        output_table.remain_ic(i) = ifthenelse(mod(in_channels, row.optimal_basic_ic) == 0, row.optimal_basic_ic, mod(in_channels, row.optimal_basic_ic));
        output_table.remain_rs(i) = ifthenelse(mod(kernel_height * kernel_width, row.optimal_basic_rs) == 0, row.optimal_basic_rs, mod(kernel_height * kernel_width, row.optimal_basic_rs));
        
        output_table.basic_iw(i) = (row.optimal_basic_ow - 1) * strides(2) + (kernel_width - 1) * dilations(2) + 1;
        output_table.basic_ih(i) = (row.optimal_basic_oh - 1) * strides(1) + (kernel_height - 1) * dilations(1) + 1;
        output_table.basic_ow_sx(i) = row.optimal_basic_ow * strides(2);
        output_table.basic_oh_sy(i) = row.optimal_basic_oh * strides(1);
        output_table.remain_iw(i) = (input_width + pads(2) + pads(4)) - output_table.basic_ow_sx(i) * (output_table.num_ow(i) - 1);
        output_table.remain_ih(i) = (input_height + pads(1) + pads(3)) - output_table.basic_oh_sy(i) * (output_table.num_oh(i) - 1);
        
        % 计算 Aiciw, Aic, Wocic, Woc, Aocow, Aoc
        % 注意：这里假设 is_int16 为 false，使用 int8 相关的计算
        % 如果需要 int16 的计算，请相应地修改这部分代码
        block_c_imap_int8 = bus_width/8;  % 假设值，请根据实际情况调整
        block_c_weight_int8 = bus_width/8;  % 假设值，请根据实际情况调整
        block_c_bias_int8 = bus_width/8;  % 假设值，请根据实际情况调整
        
        Ceil_Total_In_channels_int8 = ceil(in_channels / block_c_imap_int8) * block_c_imap_int8;
        Ceil_Total_Out_channels_int8 = ceil(output_shape(2) / block_c_weight_int8) * block_c_weight_int8;
        Ceil_Total_Out_channels_int8_bias = ceil(output_shape(2) / block_c_bias_int8) * block_c_bias_int8;
        
        output_table.Aiciw(i) = input_width * Ceil_Total_In_channels_int8;
        output_table.Aic(i) = Ceil_Total_In_channels_int8;
        output_table.Wocic(i) = in_channels * Ceil_Total_Out_channels_int8;
        output_table.Woc(i) = Ceil_Total_Out_channels_int8;
        output_table.Aocow(i) = output_width * Ceil_Total_Out_channels_int8_bias;
        output_table.Aoc(i) = Ceil_Total_Out_channels_int8_bias;
        
         output_table.in_channels(i) = in_channels;
         output_table.out_channels(i) = Ceil_Total_Out_channels_int8;
         output_table.input_width(i) = input_width;
         output_table.input_height(i) = input_height;
         output_table.output_width(i) = output_width;
         output_table.output_height(i) = output_height;
         
         
         output_table.input_bytes(i) = in_channels*input_width*input_height;
         output_table.weight_bytes(i) = Ceil_Total_Out_channels_int8*in_channels*kernel_height*kernel_width;
         output_table.bias_bytes(i) = Ceil_Total_Out_channels_int8*2;
         output_table.output_bytes(i) = Ceil_Total_Out_channels_int8*output_width*output_height;
         output_table.optimal_time(i) = row.optimal_time;
         output_table.optimal_energy(i) = row.optimal_energy;
         output_table.optimal_utilization(i) = row.optimal_utilization;
         output_table.FLOPs(i) = 2*output_width*output_height*kernel_height*kernel_width*in_channels*Ceil_Total_Out_channels_int8/1024/1024/1024;
         output_table.GOPs(i) = output_table.FLOPs(i)/output_table.optimal_time(i);
         
    end
end
GOPs = output_table.GOPs;
save GOPs GOPs
% 保存结果
writetable(output_table, 'processed_parameters.csv');

%%
% 在之前代码的末尾添加以下内容

% 选择需要导出的参数
params_to_export = {'left_padding', 'right_padding', 'top_padding', 'bottom_padding', ...
    'kernel_height', 'kernel_width', 'stride_x', 'stride_y', ...
    'dilation_x', 'dilation_y', 'zero_point_in', 'zero_point_out', 'scale', 'shift', ...
    'num_oc', 'num_ic', 'num_rs', 'num_ow', 'num_oh', 'basic_oc', 'basic_ic', 'basic_rs', ...
    'basic_ow', 'basic_oh', 'remain_oc', 'remain_ic', 'remain_rs', 'remain_ow', 'remain_oh', ...
    'basic_iw', 'basic_ih', 'basic_ow_sx', 'basic_oh_sy', 'remain_iw', 'remain_ih', ...
    'Aiciw', 'Aic', 'Wocic', 'Woc', 'Aocow', 'Aoc'};

% 创建头文件
fid = fopen('conv_params.h', 'w');
fprintf(fid, '#ifndef CONV_PARAMS_H\n#define CONV_PARAMS_H\n\n');
fprintf(fid, '#include <stdint.h>\n\n');
fprintf(fid, '#define NUM_CONV_LAYERS %d\n', height(output_table));
fprintf(fid, '#define NUM_PARAMS %d\n\n', length(params_to_export));
fprintf(fid, 'extern const int32_t conv_params[NUM_CONV_LAYERS][NUM_PARAMS];\n\n');
fprintf(fid, '#endif // CONV_PARAMS_H\n');
fclose(fid);

% 创建源文件
fid = fopen('conv_params.c', 'w');
fprintf(fid, '#include "conv_params.h"\n\n');
fprintf(fid, 'const int32_t conv_params[NUM_CONV_LAYERS][NUM_PARAMS] = {\n');

for i = 1:height(output_table)
    fprintf(fid, '    {');
    for j = 1:length(params_to_export)
        if j > 1
            fprintf(fid, ', ');
        end
        fprintf(fid, '%d', output_table.(params_to_export{j})(i));
    end
    fprintf(fid, '}%s\n', ifthenelse(i == height(output_table), '', ','));
end

fprintf(fid, '};\n');
fclose(fid);
%%

% frexp_int16 函数的 MATLAB 实现
function [scale_int16, shift] = frexp_int16(x)
    % 将小数 x 放缩到 [-1, 1) 的范围
    x_scaled = max(-1.0, min(x, 1.0 - 1e-6));
    
    % 计算指数值
    shift = ceil(abs(log2(abs(x_scaled)))) - 1;
    
    if shift > 15
        scale_int16 = round(x_scaled / (2 ^ (-30)));
        shift = 15;
    else
        % 计算尾数值
        scale_int16 = round(x_scaled / (2 ^ (-15 - shift)));
    end
end

% ifthenelse 函数实现
function result = ifthenelse(condition, true_value, false_value)
    if condition
        result = true_value;
    else
        result = false_value;
    end
end