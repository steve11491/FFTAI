% 主脚本
% 设置范围和固定值
ic_range = linspace(1, floor(min(in_channels, count_max) / (bus_width/8)), 20);
oc_range = linspace(1, floor(min(out_channels, count_max) / (bus_width/8)), 20);
oh_range = linspace(1, min(output_height, count_max), 20);
ow_range = linspace(1, min(output_width, count_max), 20);
rs_range = linspace(1, min(kernel_height * kernel_width, count_max), 20);

% 为每对变量生成数据和图表
variable_pairs = {
    {ic_range, oc_range, [median(oh_range), median(ow_range), median(rs_range)], 'ic', 'oc'},
    {oh_range, ow_range, [median(ic_range)*(bus_width/8), median(oc_range)*(bus_width/8), median(rs_range)], 'oh', 'ow'},
    {ic_range, oh_range, [median(oc_range)*(bus_width/8), median(ow_range), median(rs_range)], 'ic', 'oh'},
    {ic_range, rs_range, [median(oc_range)*(bus_width/8), median(oh_range), median(ow_range)], 'ic', 'rs'}
};

for i = 1:length(variable_pairs)
    var1_range = variable_pairs{i}{1};
    var2_range = variable_pairs{i}{2};
    fixed_vars = variable_pairs{i}{3};
    var1_name = variable_pairs{i}{4};
    var2_name = variable_pairs{i}{5};
    
    [X1, X2, Y1, Y2, Y3] = generate_data(var1_range, var2_range, fixed_vars);
    
    if strcmp(var1_name, 'ic')
        X1 = X1 * (bus_width/8);
    end
    if strcmp(var2_name, 'oc')
        X2 = X2 * (bus_width/8);
    end
    if strcmp(var1_name, 'ic')
        var1_range = var1_range * (bus_width/8);
    end
    if strcmp(var2_name, 'oc')
        var2_range = var2_range * (bus_width/8);
    end
    
    % 1. 表面图
    figure;
    subplot(3,1,1);
    surf(X1, X2, Y1);
    title('执行时间');
    xlabel(['basic\_' var1_name]); ylabel(['basic\_' var2_name]); zlabel('Time');
    subplot(3,1,2);
    surf(X1, X2, Y2);
    title('能耗');
    xlabel(['basic\_' var1_name]); ylabel(['basic\_' var2_name]); zlabel('Energy');
    subplot(3,1,3);
    surf(X1, X2, Y3);
    title('硬件利用率');
    xlabel(['basic\_' var1_name]); ylabel(['basic\_' var2_name]); zlabel('Utilization');
    sgtitle(['目标函数与basic\_' var1_name '和basic\_' var2_name '的关系']);
    saveas(gcf, ['目标函数曲面图_' var1_name '_' var2_name '.png']);

    % 2. 等高线图
    figure;
    subplot(3,1,1);
    contourf(X1, X2, Y1);
    title('执行时间');
    xlabel(['basic\_' var1_name]); ylabel(['basic\_' var2_name]);
    colorbar;
    subplot(3,1,2);
    contourf(X1, X2, Y2);
    title('能耗');
    xlabel(['basic\_' var1_name]); ylabel(['basic\_' var2_name]);
    colorbar;
    subplot(3,1,3);
    contourf(X1, X2, Y3);
    title('硬件利用率');
    xlabel(['basic\_' var1_name]); ylabel(['basic\_' var2_name]);
    colorbar;
    sgtitle(['目标函数等高线图 - basic\_' var1_name ' vs basic\_' var2_name]);
    saveas(gcf, ['目标函数等高线图_' var1_name '_' var2_name '.png']);

    % 3. 热图
    figure;
    subplot(3,1,1);
    imagesc(var1_range, var2_range, Y1);
    title('执行时间热图');
    xlabel(['basic\_' var1_name]);
    ylabel(['basic\_' var2_name]);
    colorbar;
    axis xy;  % 这将使y轴从下到上增加

    subplot(3,1,2);
    imagesc(var1_range, var2_range, Y2);
    title('能耗热图');
    xlabel(['basic\_' var1_name]);
    ylabel(['basic\_' var2_name]);
    colorbar;
    axis xy;

    subplot(3,1,3);
    imagesc(var1_range, var2_range, Y3);
    title('硬件利用率热图');
    xlabel(['basic\_' var1_name]);
    ylabel(['basic\_' var2_name]);
    colorbar;
    axis xy;

    sgtitle(['热图 - basic\_' var1_name ' vs basic\_' var2_name]);
    saveas(gcf, ['热图_' var1_name '_' var2_name '.png']);
end

% 3D散点图：三个目标函数
figure;
scatter3(Y1(:), Y2(:), Y3(:), 50, Y3(:), 'filled');
xlabel('Execution Time');
ylabel('Energy Consumption');
zlabel('Hardware Utilization');
title('目标函数3D散点图');
colorbar;
saveas(gcf, '目标函数3D散点图.png');

% 箱线图：目标函数的分布
figure;
boxplot([Y1(:), Y2(:), Y3(:)], 'Labels', {'Time', 'Energy', 'Utilization'});
title('目标函数分布');
saveas(gcf, '目标函数箱线图.png');

% 生成数据的函数
function [X1, X2, Y1, Y2, Y3] = generate_data(var1_range, var2_range, fixed_vars)
    [X1, X2] = meshgrid(var1_range, var2_range);
    Y1 = zeros(size(X1));
    Y2 = zeros(size(X1));
    Y3 = zeros(size(X1));
    
    for i = 1:numel(X1)
        x = [X1(i), X2(i), fixed_vars(1), fixed_vars(2), fixed_vars(3)];
        y = multi_objective(x);
        Y1(i)=y(1);
        Y2(i)=y(2); 
        Y3(i)=y(3);
    end
    Y3 = -Y3; % 转换回正的利用率
end

% 三目标函数
function f = multi_objective(x)
    time = best_time_func(x);
    energy = best_energy_func(x);
    utilization = hardware_utilization(x);
    f = [time, energy, -utilization]; % 注意这里使用负的利用率，因为我们要最大化利用率
end