

% 求解最优分块变量的函数
function [x, fval] = solve_optimal_blocking(in_channels, input_height, input_width, ...
    out_channels, kernel_height, kernel_width, padding, stride, dilation,output_height, output_width,objective_type)
    rng(0);
    global omap_buff_depth imap_buff_depth weight_buff_depth bus_width
    global block_ic block_oc count_max

    % 定义目标函数
    objFun = @best_time_func;

    % 定义约束条件
    nonlcon = @constraint_func;

    % 设置遗传算法选项
    options = optimoptions('ga', ...
        'PopulationSize', 100, ...
        'MaxGenerations', 100, ...
        'PlotFcn', @gaplotbestf, ...
        'Display', 'off');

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



