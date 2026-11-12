% 主脚本

% 清除工作空间和关闭所有图形窗口
clear all;
close all;
clc;

% 读取CSV文件
data = readtable('node_info.csv');

% 存储结果的结构体数组
results = struct('name', {}, 'op_type', {}, 'basic_ic', {}, 'basic_oc', {}, 'basic_oh', {}, 'basic_ow', {}, 'basic_rs', {}, 'time', {}, 'energy', {}, 'utilization', {});

% 设置全局变量
global omap_buff_depth imap_buff_depth weight_buff_depth bus_width
global block_ic block_oc count_max Edram Ebuffer freq
global in_channels output_height output_width
global input_height
global input_width
global out_channels
global kernel_height
global kernel_width
global padding
global stride
global dilation
omap_buff_depth = 2^11;
imap_buff_depth = 2^11;
weight_buff_depth = 2^11;
bus_width = 64;
Edram = 50;
Ebuffer = 1;
freq = 1.5e8;
block_ic = 16;
block_oc = 16;
count_max = 256;

% 遍历每一行并求解最优分块变量
for i = 1:height(data)
% for i = 1:3
    row = data(i, :);
    
    % 检查操作类型
    op_type = row.op_type{1};
    if ~strcmp(op_type, 'Conv')
        % 如果不是卷积层，跳过优化
        results(i).name = row.name{1};
        results(i).op_type = op_type;
        continue;
    end
    
    % 解析输入参数
    input_shape_str = extractBetween(row.input_shape_0{1}, '[', ']');
    input_shape = str2num(input_shape_str{1});
    in_channels = input_shape(2);
    input_height = input_shape(3);
    input_width = input_shape(4);
    
    output_shape_str = extractBetween(row.output_shape{1}, '[', ']');
    output_shape = str2num(output_shape_str{1});
    out_channels = output_shape(2);
    
    if ~isempty(row.kernel_shape{1})
        kernel_shape_str = row.kernel_shape{1};
        kernel_shape = str2num(kernel_shape_str);
        kernel_height = kernel_shape(1);
        kernel_width = kernel_shape(2);
    else
        kernel_height = 1;
        kernel_width = 1;
    end
    
    if ~isempty(row.pads{1})
        padding_str = row.pads{1};
        padding = str2num(padding_str);
        padding = [padding(1), padding(2)];
    else
        padding = [0, 0];
    end
    
    if ~isempty(row.strides{1})
        stride_str = row.strides{1};
        stride = str2num(stride_str);
    else
        stride = [1, 1];
    end
    
    if ~isempty(row.dilations{1})
        dilation_str = row.dilations{1};
        dilation = str2num(dilation_str);
    else
        dilation = [1, 1];
    end
%     in_channels
%     input_height
%     input_width
%     out_channels
%     kernel_height
%     kernel_width
%     padding
%     stride
%     dilation
    op_name = row.name{1};
    if in_channels < 8 %输入通道扩展
        in_channels = ceil(in_channels*kernel_width/(bus_width/8))*(bus_width/8);
        input_width = floor((input_width + 2 * padding(2) - dilation(2) * (kernel_width - 1) - 1) / stride(2)) + 1;
        kernel_width = 1;
        padding(2) = 0;
        stride(2) = 1;
        dilation(2) = 1;
    end
    output_width = floor((input_width + 2*padding(2) - dilation(2)*(kernel_width-1) - 1) / stride(2)) + 1;
    output_height = floor((input_height + 2*padding(1) - dilation(1)*(kernel_height-1) - 1) / stride(1)) + 1;
    
    out_channels = ceil(out_channels / (bus_width/8))*(bus_width/8);
    % 求解最优分块变量
    [optimal_blocking, fval] = solve_optimal_blocking(in_channels, input_height, input_width, ...
        out_channels, kernel_height, kernel_width, padding, stride, dilation ,output_height, output_width,'time');
    
    % [optimal_blocking, fval] = get_best_x()
    fval(1)=best_time_func([optimal_blocking(1)/(bus_width/8),optimal_blocking(2)/(bus_width/8),optimal_blocking(3:5)])
    fval(2)=best_energy_func([optimal_blocking(1)/(bus_width/8),optimal_blocking(2)/(bus_width/8),optimal_blocking(3:5)])
    fval(3)=hardware_utilization([optimal_blocking(1)/(bus_width/8),optimal_blocking(2)/(bus_width/8),optimal_blocking(3:5)])
    [energy_buff,energy_ddr]=best_energy_func2([optimal_blocking(1)/(bus_width/8),optimal_blocking(2)/(bus_width/8),optimal_blocking(3:5)])
    
    % 存储结果
    results(i).name = row.name{1};
    results(i).op_type = op_type;
    results(i).basic_ic = optimal_blocking(1);
    results(i).basic_oc = optimal_blocking(2);
    results(i).basic_oh = optimal_blocking(3);
    results(i).basic_ow = optimal_blocking(4);
    results(i).basic_rs = optimal_blocking(5);
    results(i).time = fval(1);
    results(i).energy = fval(2);
    results(i).utilization = fval(3);
    results(i).energy_buff = energy_buff;
    results(i).energy_ddr = energy_ddr;
end
save solve_result.mat
%%
% % 将结果转换为表格并保存
% results_table = struct2table(results);
% writetable(results_table, 'optimal_blocking_results.csv');
% 
% % 只选择卷积层的结果进行可视化
% conv_results = results([results.op_type] == "Conv");
% 
% % 可视化结果
% figure('Position', [100, 100, 1200, 800]);
% subplot(2, 3, 1);
% bar([conv_results.basic_ic]);
% title('Optimal basic\_ic');
% xlabel('Conv Layer');
% ylabel('Value');
% 
% subplot(2, 3, 2);
% bar([conv_results.basic_oc]);
% title('Optimal basic\_oc');
% xlabel('Conv Layer');
% ylabel('Value');
% 
% subplot(2, 3, 3);
% bar([conv_results.basic_oh]);
% title('Optimal basic\_oh');
% xlabel('Conv Layer');
% ylabel('Value');
% 
% subplot(2, 3, 4);
% bar([conv_results.basic_ow]);
% title('Optimal basic\_ow');
% xlabel('Conv Layer');
% ylabel('Value');
% 
% subplot(2, 3, 5);
% bar([conv_results.basic_rs]);
% title('Optimal basic\_rs');
% xlabel('Conv Layer');
% ylabel('Value');
% 
% sgtitle('Optimal Blocking Variables for Convolution Layers');
% saveas(gcf, 'optimal_blocking_variables.png');
% 
% % 热力图
% figure('Position', [100, 100, 1200, 800]);
% heatmap_data = [[conv_results.basic_ic]', [conv_results.basic_oc]', [conv_results.basic_oh]', [conv_results.basic_ow]', [conv_results.basic_rs]'];
% imagesc(heatmap_data);
% colorbar;
% title('Heatmap of Optimal Blocking Variables for Convolution Layers');
% xlabel('Blocking Variables');
% ylabel('Conv Layer');
% set(gca, 'XTickLabel', {'basic\_ic', 'basic\_oc', 'basic\_oh', 'basic\_ow', 'basic\_rs'});
% saveas(gcf, 'optimal_blocking_heatmap.png');
% 
% 将结果转换为表格并保存
results_table = struct2table(results);
writetable(results_table, 'optimal_blocking_results.csv');

% 只选择卷积层的结果进行可视化
conv_indices = strcmp({results.op_type}, 'Conv');
conv_results = results(conv_indices);

% 可视化结果
figure('Position', [100, 100, 1200, 800]);

subplot(2, 3, 1);
bar([conv_results.basic_ic]);
title('Optimal basic\_ic');
xlabel('Conv Layer 编号');
ylabel('Value');

subplot(2, 3, 2);
bar([conv_results.basic_oc]);
title('Optimal basic\_oc');
xlabel('Conv Layer 编号');
ylabel('Value');

subplot(2, 3, 3);
bar([conv_results.basic_oh]);
title('Optimal basic\_oh');
xlabel('Conv Layer 编号');
ylabel('Value');

subplot(2, 3, 4);
bar([conv_results.basic_ow]);
title('Optimal basic\_ow');
xlabel('Conv Layer 编号');
ylabel('Value');

subplot(2, 3, 5);
bar([conv_results.basic_rs]);
title('Optimal basic\_rs');
xlabel('Conv Layer 编号');
ylabel('Value');

sgtitle('Optimal Blocking Variables for Convolution Layers');
saveas(gcf, 'optimal_blocking_variables.png');




% 热力图
figure('Position', [309,156,1364,700]);
heatmap_data = [[conv_results.basic_ic]', [conv_results.basic_oc]', [conv_results.basic_oh]', [conv_results.basic_ow]', [conv_results.basic_rs]'];
imagesc(heatmap_data);
colorbar;
title('Heatmap of Optimal Blocking Variables for Convolution Layers');
xlabel('Blocking Variables');
ylabel('Conv Layer');

% 修改 x 轴标签
set(gca, 'XTick', 1:5);
set(gca, 'XTickLabel', {'basic\_ic', 'basic\_oc', 'basic\_oh', 'basic\_ow', 'basic\_rs'});

% 添加 y 轴标签（卷积层名称）
conv_names = {conv_results.name};
set(gca, 'YTick', 1:length(conv_names));
set(gca, 'YTickLabel', conv_names);

% 调整图像以适应所有标签
set(gca, 'TickLabelInterpreter', 'none');  % 避免将下划线解释为下标
set(gcf, 'Position', [100, 100, 1500, 1000]);  % 增大图像尺寸

% 旋转 y 轴标签以增加可读性
xtickangle(45);

saveas(gcf, 'optimal_blocking_heatmap.png');


% % 可视化结果
% figure('Position', [100, 100, 1200, 600]);
% 
% % 准备数据
% data = [[conv_results.basic_ic]', [conv_results.basic_oc]', [conv_results.basic_oh]', [conv_results.basic_ow]', [conv_results.basic_rs]'];
% 
% % 创建堆叠条形图
% b = bar(data, 'grouped');
% 
% % 设置图表标题和标签
% title('Optimal Blocking Variables for Convolution Layers');
% xlabel('Conv Layer (Index)');
% ylabel('Value');
% legend({'basic\_ic', 'basic\_oc', 'basic\_oh', 'basic\_ow', 'basic\_rs'}, 'Location', 'bestoutside');
% 
% % 设置 x 轴标签为编号
% set(gca, 'XTick', 1:length(conv_results));
% 
% % 添加数值标签
% for i = 1:length(b)
%     xtips = b(i).XEndPoints;
%     ytips = b(i).YEndPoints;
%     labels = string(b(i).YData);
%     text(xtips, ytips, labels, 'HorizontalAlignment', 'center', 'VerticalAlignment', 'bottom', 'FontSize', 8);
% end
% 
% % 调整图表以适应所有元素
% set(gcf, 'Position', [100, 100, 1500, 700]);  % 增大图像尺寸
% 
% % 保存图表
% saveas(gcf, 'optimal_blocking_variables_combined.png');
% 
% % 输出卷积层名称和对应的索引
% for i = 1:length(conv_results)
%     fprintf('%d: %s\n', i, conv_results(i).name);
% end

%%
% 提取卷积层的数据
conv_indices = strcmp({results.op_type}, 'Conv');
conv_results = results(conv_indices);

% 准备数据
layer_indices = 1:length(conv_results);
times = [conv_results.time];
energies = [conv_results.energy];
energies_buff = [conv_results.energy_buff];
energies_ddr = [conv_results.energy_ddr];
utilizations = [conv_results.utilization];

% 创建图形
figure('Position', [100, 100, 1200, 900]);

% 执行时间曲线
% 执行时间和GOPs曲线
subplot(3,1,1);
yyaxis left
plot(layer_indices, times, '-o', 'LineWidth', 2);
ylabel('Time (s)');
load GOPs.mat
yyaxis right
plot(layer_indices, GOPs, '-s', 'LineWidth', 2);
ylabel('Real GOPs');

title('Execution Time and GOPs for Convolution Layers');
xlabel('Conv Layer Index');
grid on;
legend('Execution Time', 'Real GOPs', 'Location', 'best');


% 能耗曲线
subplot(3,1,2);
plot(layer_indices, energies, '-o', 'LineWidth', 2);
hold on 
plot(layer_indices, energies_buff, '-o', 'LineWidth', 2);
hold on 
plot(layer_indices, energies_ddr, '-o', 'LineWidth', 2);
hold on 
title('Energy Consumption for Convolution Layers');
xlabel('Conv Layer Index');
ylabel('Energy (J)');
legend('Energy', 'Energy SRAM', 'Energy DRAM', 'best');

grid on;

% 硬件利用率曲线
subplot(3,1,3);
plot(layer_indices, utilizations, '-o', 'LineWidth', 2);
grid on;
yyaxis left
plot(layer_indices, utilizations, '-o', 'LineWidth', 2);
ylabel('Hardware Utilization');
yyaxis right
plot(layer_indices, GOPs/(100*freq/1e8), '-s', 'LineWidth', 2);
ylabel('GOPs Utilization');
xlabel('Conv Layer Index');
title('Utilization for Convolution Layers');
grid on;
legend('Hardware Utilization', 'GOPs Utilization', 'Location', 'best');

% 调整整体布局
sgtitle('Performance Metrics for Convolution Layers');
set(gcf, 'Position', [100, 100, 1200, 900]);

% 保存图形
saveas(gcf, 'conv_layers_performance_metrics.png');


% 创建图形
figure('Position', [100, 100, 1200, 900]);

% 执行时间曲线
% 执行时间和GOPs曲线
times(1)=times(1);
subplot(3,1,1);
yyaxis left
plot(layer_indices, times, '-o', 'LineWidth', 2);
ylabel('Time (s)');
load GOPs.mat
yyaxis right
plot(layer_indices, GOPs, '-s', 'LineWidth', 2);
ylabel('Real GOPs');

title('Execution Time and GOPs for Convolution Layers');
xlabel('Conv Layer Index');
grid on;
legend('Execution Time', 'Real GOPs', 'Location', 'best');

% 硬件利用率曲线
subplot(3,1,2);
plot(layer_indices, utilizations, '-o', 'LineWidth', 2);
grid on;
yyaxis left
plot(layer_indices, utilizations, '-o', 'LineWidth', 2);
ylabel('Hardware Utilization');
yyaxis right
plot(layer_indices, GOPs/(100*freq/1e8), '-s', 'LineWidth', 2);
ylabel('GOPs Utilization');
xlabel('Conv Layer Index');
title('Utilization for Convolution Layers');
grid on;
legend('Hardware Utilization', 'GOPs Utilization', 'Location', 'best');

% 能耗曲线
subplot(3,1,3);
plot(layer_indices, energies, '-o', 'LineWidth', 2);
hold on 
plot(layer_indices, energies_buff, '-o', 'LineWidth', 2);
hold on 
plot(layer_indices, energies_ddr, '-o', 'LineWidth', 2);
hold on 
title('Energy Consumption for Convolution Layers');
xlabel('Conv Layer Index');
ylabel('Energy (J)');
legend('Energy', 'Energy SRAM', 'Energy DRAM', 'best');

grid on;

% 调整整体布局
sgtitle('Performance Metrics for Convolution Layers');
set(gcf, 'Position', [100, 100, 1200, 900]);

% 保存图形
saveas(gcf, 'conv_layers_performance_metrics2.png');

% 输出卷积层名称和对应的索引
fprintf('Convolution Layer Index - Name Mapping:\n');
for i = 1:length(conv_results)
    fprintf('%d: %s\n', i, conv_results(i).name);
end
%%
% 可选：创建一个组合图，显示所有指标
figure('Position', [100, 100, 1200, 600]);

% 归一化数据以便在同一尺度上比较
normalized_times = (times - min(times)) / (max(times) - min(times));
normalized_energies = (energies - min(energies)) / (max(energies) - min(energies));

yyaxis left;
plot(layer_indices, normalized_times, '--o', 'LineWidth', 2);
hold on;
plot(layer_indices, normalized_energies, '-s', 'LineWidth', 2);
ylabel('Normalized Time and Energy');

yyaxis right;
plot(layer_indices, utilizations, '-^', 'LineWidth', 2);
ylabel('Utilization');

title('Combined Performance Metrics for Convolution Layers');
xlabel('Conv Layer Index');
legend('Normalized Time', 'Normalized Energy', 'Utilization', 'Location', 'bestoutside');
grid on;

% 保存组合图
saveas(gcf, 'conv_layers_combined_metrics.png');

%%
% 读取原始的 node_info.csv 文件
original_data = readtable('node_info.csv');

% 确保 results 结构体数组的长度与 original_data 相同
assert(length(results) == height(original_data), 'Results数量与原始数据行数不匹配');

% 创建新的列来存储最优解参数
new_columns = {'optimal_basic_ic', 'optimal_basic_oc', 'optimal_basic_oh', 'optimal_basic_ow', 'optimal_basic_rs', 'optimal_time', 'optimal_energy', 'optimal_utilization'};
for col = new_columns
    original_data.(col{1}) = NaN(height(original_data), 1);
end

% 将最优解参数填入相应的行
for i = 1:length(results)
    if strcmp(results(i).op_type, 'Conv')
        original_data.optimal_basic_ic(i) = results(i).basic_ic;
        original_data.optimal_basic_oc(i) = results(i).basic_oc;
        original_data.optimal_basic_oh(i) = results(i).basic_oh;
        original_data.optimal_basic_ow(i) = results(i).basic_ow;
        original_data.optimal_basic_rs(i) = results(i).basic_rs;
        original_data.optimal_time(i) = results(i).time;
        original_data.optimal_energy(i) = results(i).energy;
        original_data.optimal_utilization(i) = results(i).utilization;
    end
end

% 保存更新后的数据到新的 CSV 文件
writetable(original_data, 'node_info_with_optimal_params.csv');

fprintf('更新后的数据已保存到 node_info_with_optimal_params.csv\n');