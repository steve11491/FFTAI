% 多目标遗传算法优化 - 最小化执行时间和能耗

% 清除工作空间和关闭所有图形窗口
% clear all;
% close all;
% clc;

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
% in_channels = 24;
% input_height = 640;
% input_width = 320;
% out_channels = 32;
% kernel_height = 6;
% kernel_width = 1;
% padding = [2, 0];
% stride = [1, 1];
% dilation = [1, 1];
in_channels = 32;
input_height = 128;
input_width = 128;
out_channels = 64;
kernel_height = 3;
kernel_width = 3;
padding = [2, 2];
stride = [1, 1];
dilation = [1, 1];

output_width = floor((input_width + 2*padding(2) - dilation(2)*(kernel_width-1) - 1) / stride(2)) + 1;
output_height = floor((input_height + 2*padding(1) - dilation(1)*(kernel_height-1) - 1) / stride(1)) + 1;
Edram = 50;
Ebuffer = 1;
freq = 1.5e8;
block_ic = 16;
block_oc = 16;
count_max = 256;
test_time=best_time_func([24/(bus_width/8),32/(bus_width/8),20,20,6])
test_energy=best_energy_func([24/(bus_width/8),32/(bus_width/8),20,20,6])
%%

% 定义三目标函数
objFun = @(x) multi_objective(floor(x));

% 定义约束条件
nonlcon = @(x) constraint_func(floor(x));

% 设置遗传算法选项
options = optimoptions('gamultiobj', ...
    'PopulationSize', 300, ... % 增加种群大小以处理更复杂的问题
    'MaxGenerations', 300, ... % 增加最大代数
    'PlotFcn', {@gaplotpareto, @gaplotscorediversity}, ...
    'Display', 'iter');

% 定义变量的下界和上界
lb = [1, 1, 1, 1, 1];  % basic_ic_scaled, basic_oc_scaled, basic_oh, basic_ow, basic_rs
ub = [floor(min(in_channels, count_max) / (bus_width/8)), ...
      floor(min(out_channels, count_max) / (bus_width/8)), ...
      min(output_height, count_max), ...
      min(output_width, count_max), ...
      min(kernel_height * kernel_width, count_max)];

% 运行多目标遗传算法
[x, fval] = gamultiobj(objFun, 5, [], [], [], [], lb, ub, nonlcon, options);

% 反向缩放 basic_ic 和 basic_oc，并确保结果为整数
x = floor(x);
x(:,1) = x(:,1) * (bus_width/8);
x(:,2) = x(:,2) * (bus_width/8);

% 输出结果
fprintf('Pareto 最优解：\n');
disp(x);
fprintf('对应的目标函数值 [执行时间, 能耗, -硬件利用率]：\n');
disp(fval);

% 保存结果到CSV文件
result_table = array2table([x, fval], 'VariableNames', {'basic_ic', 'basic_oc', 'basic_oh', 'basic_ow', 'basic_rs', 'execution_time', 'energy', 'negative_utilization'});
result_table.utilization = -result_table.negative_utilization; % 转换回正的利用率
writetable(result_table, 'pareto_optimal_solutions.csv');

% 绘制 3D Pareto 前沿
figure;
scatter3(fval(:,1), fval(:,2), -fval(:,3), 'filled');
xlabel('执行时间 (秒)');
ylabel('能耗 (J)');
zlabel('硬件利用率');
title('3D Pareto 前沿');
saveas(gcf, 'pareto_front_3d.png');
%%
optimal_blocking=x(103,:);
fval_time = best_time_func([optimal_blocking(1)/(bus_width/8),optimal_blocking(2)/(bus_width/8),optimal_blocking(3:5)]);
fval_energy = best_energy_func([optimal_blocking(1)/(bus_width/8),optimal_blocking(2)/(bus_width/8),optimal_blocking(3:5)]);

figure;
h = bar(optimal_blocking);
set(gca, 'XTickLabel', {'basic\_ic', 'basic\_oc', 'basic\_oh', 'basic\_ow', 'basic\_rs'});
title(['能耗 ',num2str(fval_energy,'%.6f'),' J,当前执行时间',num2str(fval_time,'%.6f'),'秒']);
ylabel('参数值');

% 在柱子上方添加数值标签
text(h.XEndPoints, h.YEndPoints, string(h.YData), ...
    'HorizontalAlignment', 'center', ...
    'VerticalAlignment', 'bottom');

% 调整y轴的范围，确保标签不会被切off
ylim([0, max(x(1,:))*1.1]);

saveas(gcf, 'best_time_energy_parameters.png');

% 三目标函数
function f = multi_objective(x)
    time = best_time_func(x);
    energy = best_energy_func(x);
    utilization = hardware_utilization(x);
    f = [time, energy, -utilization]; % 注意这里使用负的利用率，因为我们要最大化利用率
end


