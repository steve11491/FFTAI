% 单目标遗传算法优化 - 最小化执行时间

% 清除工作空间和关闭所有图形窗口
clear all;
close all;
clc;

% 问题参数设置
global omap_buff_depth imap_buff_depth weight_buff_depth bus_width
global in_channels input_height input_width out_channels
global kernel_height kernel_width padding stride dilation
global output_width output_height Edram Ebuffer freq block_ic block_oc
rng(0);
omap_buff_depth = 2^11;
imap_buff_depth = 2^11;
weight_buff_depth = 2^11;
bus_width = 64;
% model9_cv2
% in_channels = 1024;
% input_height = 20;
% input_width = 20;
% out_channels = 512;
% kernel_height = 1;
% kernel_width = 1;
% padding = [0, 0];
% stride = [1, 1];
% dilation = [1, 1];

% model0
in_channels = 24;
input_height = 640;
input_width = 320;
out_channels = 32;
kernel_height = 6;
kernel_width = 1;
padding = [2, 0];
stride = [2, 1];
dilation = [1, 1];

% in_channels = 32;
% input_height = 128;
% input_width = 128;
% out_channels = 64;
% kernel_height = 3;
% kernel_width = 3;
% padding = [2, 2];
% stride = [1, 1];
% dilation = [1, 1];

output_width = floor((input_width + 2*padding(2) - dilation(2)*(kernel_width-1) - 1) / stride(2)) + 1;
output_height = floor((input_height + 2*padding(1) - dilation(1)*(kernel_height-1) - 1) / stride(1)) + 1;
Edram = 560;
Ebuffer = 3.36;
freq = 1.5e8;
block_ic = 16;
block_oc = 16;
count_max = 256;
test_time=best_time_func([24/(bus_width/8),32/(bus_width/8),20,20,6])
%%

% 定义目标函数
objFun = @best_time_func;

% 定义约束条件
nonlcon = @constraint_func;

% 设置遗传算法选项
options = optimoptions('ga', ...
    'PopulationSize', 100, ...
    'MaxGenerations', 100, ...
    'PlotFcn', @gaplotbestf, ...
    'Display', 'iter');

% 定义变量的下界和上界
lb = [1, 1, 1, 1, 1];  % basic_ic_scaled, basic_oc_scaled, basic_oh, basic_ow, basic_rs
ub = [floor(min(in_channels, count_max) / (bus_width/8)), ...
      floor(min(out_channels, count_max) / (bus_width/8)), ...
      min(output_height, count_max), ...
      min(output_width, count_max), ...
      min(kernel_height * kernel_width, count_max)];

% 定义整数约束
intcon = 1:5;  % 所有5个变量都是整数

% 运行遗传算法
[x, fval] = ga(objFun, 5, [], [], [], [], lb, ub, nonlcon, intcon, options);
fval_energy = best_energy_func(x);
% 反向缩放 basic_ic 和 basic_oc
x(1) = x(1) * (bus_width/8);
x(2) = x(2) * (bus_width/8);

% % [x2, fval2] = get_best_x()
%  [x2, fval2] = solve_optimal_blocking(in_channels, input_height, input_width, ...
%     out_channels, kernel_height, kernel_width, padding, stride, dilation, output_height, output_width,"time");

% 输出结果
fprintf('最佳参数:\n');
fprintf('basic_ic = %d\n', x(1));
fprintf('basic_oc = %d\n', x(2));
fprintf('basic_oh = %d\n', x(3));
fprintf('basic_ow = %d\n', x(4));
fprintf('basic_rs = %d\n', x(5));
fprintf('最佳执行时间 = %.6f 秒\n', fval);
fprintf('能耗 = %.6f J\n', fval_energy);

% 保存结果到CSV文件
result_table = array2table([x, fval,fval_energy], 'VariableNames', {'basic_ic', 'basic_oc', 'basic_oh', 'basic_ow', 'basic_rs', 'execution_time','energy'});
writetable(result_table, 'best_time_solution.csv');


% 绘制最佳参数柱状图
figure;
h = bar(x);
set(gca, 'XTickLabel', {'basic\_ic', 'basic\_oc', 'basic\_oh', 'basic\_ow', 'basic\_rs'});
title(['最小执行时间 ',num2str(fval,'%.6f'),' 秒,当前能耗',num2str(fval_energy,'%.6f'),' J']);
ylabel('参数值');

% 在柱子上方添加数值标签
text(h.XEndPoints, h.YEndPoints, string(h.YData), ...
    'HorizontalAlignment', 'center', ...
    'VerticalAlignment', 'bottom');

% 调整y轴的范围，确保标签不会被切off
ylim([0, max(x)*1.1]);

saveas(gcf, 'best_time_parameters.png');


function [x, fval] = get_best_x()
global in_channels count_max out_channels bus_width output_height output_width kernel_height kernel_width
    % 定义目标函数
    objFun = @best_time_func;

    % 定义约束条件
    nonlcon = @constraint_func;

    % 设置遗传算法选项
    options = optimoptions('ga', ...
        'PopulationSize', 100, ...
        'MaxGenerations', 100, ...
        'PlotFcn', @gaplotbestf, ...
        'Display', 'iter');

    % 定义变量的下界和上界
    lb = [1, 1, 1, 1, 1];  % basic_ic_scaled, basic_oc_scaled, basic_oh, basic_ow, basic_rs
    ub = [floor(min(in_channels, count_max) / (bus_width/8)), ...
          floor(min(out_channels, count_max) / (bus_width/8)), ...
          min(output_height, count_max), ...
          min(output_width, count_max), ...
          min(kernel_height * kernel_width, count_max)];

    % 定义整数约束
    intcon = 1:5;  % 所有5个变量都是整数

    % 运行遗传算法
    [x, fval] = ga(objFun, 5, [], [], [], [], lb, ub, nonlcon, intcon, options);

    % 反向缩放 basic_ic 和 basic_oc
    x(1) = x(1) * (bus_width/8);
    x(2) = x(2) * (bus_width/8);

end



