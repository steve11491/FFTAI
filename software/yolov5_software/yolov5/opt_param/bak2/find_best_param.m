% 单目标遗传算法优化 - 卷积层参数优化

% 清除工作空间和关闭所有图形窗口
clear all;
close all;
clc;

% 问题参数设置
global omap_buff_depth imap_buff_depth weight_buff_depth bus_width
global in_channels input_height input_width out_channels
global kernel_height kernel_width padding stride dilation
global output_width output_height Edram Ebuffer freq block_ic block_oc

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
stride = [1, 1];
dilation = [1, 1];
output_width = floor((input_width + 2*padding(2) - dilation(2)*(kernel_width-1) - 1) / stride(2)) + 1;
output_height = floor((input_height + 2*padding(1) - dilation(1)*(kernel_height-1) - 1) / stride(1)) + 1;
Edram = 90;
Ebuffer = 1;
freq = 2e8;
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

% 反向缩放 basic_ic 和 basic_oc
x(1) = x(1) * (bus_width/8);
x(2) = x(2) * (bus_width/8);

% 输出结果
fprintf('最佳参数:\n');
fprintf('basic_ic = %d\n', x(1));
fprintf('basic_oc = %d\n', x(2));
fprintf('basic_oh = %d\n', x(3));
fprintf('basic_ow = %d\n', x(4));
fprintf('basic_rs = %d\n', x(5));
fprintf('最佳适应度 (执行时间) = %.6f 秒\n', fval);

% 保存结果到CSV文件
result_table = table({'basic_ic'; 'basic_oc'; 'basic_oh'; 'basic_ow'; 'basic_rs'}, x', ...
    'VariableNames', {'Parameter', 'Value'});
writetable(result_table, 'best_parameters.csv');

% 绘制最佳参数柱状图
figure;
bar(x);
set(gca, 'XTickLabel', {'basic_ic', 'basic_oc', 'basic_oh', 'basic_ow', 'basic_rs'});
title('最佳参数值');
ylabel('参数值');
saveas(gcf, 'best_parameters.png');

% 目标函数定义

function time = best_time_func(x)
    global in_channels out_channels output_height output_width
    global kernel_height kernel_width stride dilation bus_width
    global block_ic block_oc freq

    basic_ic = x(1) * (bus_width/8);
    basic_oc = x(2) * (bus_width/8);
    basic_oh = x(3);
    basic_ow = x(4);
    basic_rs = x(5);
    
    num_ow = ceil(output_width / basic_ow);
    num_oh = ceil(output_height / basic_oh);
    num_oc = ceil(out_channels / basic_oc);
    num_ic = ceil(in_channels / basic_ic);
    num_rs = ceil(kernel_height * kernel_width / basic_rs);

    basic_iw = (basic_ow - 1) * stride(2) + (kernel_width - 1) * dilation(2) + 1;
    basic_ih = (basic_oh - 1) * stride(1) + (kernel_height - 1) * dilation(1) + 1;

    cal_time = basic_ow * basic_oh * basic_rs * ...
               ceil(basic_ic / block_ic) * ceil(basic_oc / (block_oc*2));
    load_imap_time = basic_iw * basic_ih * ceil(basic_ic / (bus_width / 8)) * ...
                     (ceil(basic_ic / (bus_width / 8)) / (ceil(basic_ic / (bus_width / 8)) + 3));
    load_weight_time = basic_ic * basic_rs * ceil(basic_oc / (bus_width / 8)) * ...
                       (ceil(basic_oc / (bus_width / 8)) / (ceil(basic_oc / (bus_width / 8)) + 3));
    write_omap_time = basic_ow * basic_oh * ceil(basic_oc / (bus_width / 8)) * ...
                      (ceil(basic_oc / (bus_width / 8)) / (ceil(basic_oc / (bus_width / 8)) + 6));

    max_load_time = max(load_imap_time, load_weight_time);
    max_exe_time = max([cal_time, load_imap_time, load_weight_time, write_omap_time]);

    cal_number = num_rs * num_ic * num_ow * num_oh * num_oc;
    max_exe_time = max_load_time + cal_number * max_exe_time + write_omap_time;

    time = max_exe_time / freq;
end

% 约束函数定义
function [c, ceq] = constraint_func(x)
    global omap_buff_depth weight_buff_depth imap_buff_depth
    global kernel_height kernel_width stride dilation
    global block_ic block_oc bus_width

    basic_ic = x(1) * (bus_width/8);
    basic_oc = x(2) * (bus_width/8);
    basic_oh = x(3);
    basic_ow = x(4);
    basic_rs = x(5);

    basic_iw = (basic_ow - 1) * stride(2) + (kernel_width - 1) * dilation(2) + 1;
    basic_ih = (basic_oh - 1) * stride(1) + (kernel_height - 1) * dilation(1) + 1;

    c1 = basic_ow * basic_oh * ceil(basic_oc / (block_oc * 2)) - omap_buff_depth;
    c2 = basic_ic * basic_rs * ceil(basic_oc / (block_oc * 2)) - weight_buff_depth;
    c3 = basic_iw * basic_ih * ceil(basic_ic / (block_ic * 2)) - imap_buff_depth;
    
    c = [c1; c2; c3];
    ceq = [];
end