% 主脚本
% 设置范围和固定值
ic_range = linspace(1, floor(min(in_channels, count_max) / (bus_width/8)), 20);
oc_range = linspace(1, floor(min(out_channels, count_max) / (bus_width/8)), 20);
oh_range = linspace(1, min(output_height, count_max), 20);
ow_range = linspace(1, min(output_width, count_max), 20);
rs_range = linspace(1, min(kernel_height * kernel_width, count_max), 20);
fixed_vars = [median(oh_range), median(ow_range), median(rs_range)];

% 生成数据
[X1, X2, Y1, Y2, Y3] = generate_data(ic_range, oc_range, fixed_vars);
X1 = X1*(bus_width/8);
X2 = X2*(bus_width/8);

% 1. 表面图：basic_ic vs basic_oc
figure;
subplot(3,1,1);
surf(X1, X2, Y1);
title('执行时间');
xlabel('basic\_ic'); ylabel('basic\_oc'); zlabel('Time');
subplot(3,1,2);
surf(X1, X2, Y2);
title('能耗');
xlabel('basic\_ic'); ylabel('basic\_oc'); zlabel('Energy');
subplot(3,1,3);
surf(X1, X2, Y3);
title('硬件利用率');
xlabel('basic\_ic'); ylabel('basic\_oc'); zlabel('Utilization');
sgtitle('目标函数与basic\_ic和basic\_oc的关系');
saveas(gcf, '目标函数曲面图.png');

% 2. 等高线图：basic_ic vs basic_oc
figure;
subplot(3,1,1);
contourf(X1, X2, Y1);
title('执行时间');
xlabel('basic\_ic'); ylabel('basic\_oc');
colorbar;
subplot(3,1,2);
contourf(X1, X2, Y2);
title('能耗');
xlabel('basic\_ic'); ylabel('basic\_oc');
colorbar;
subplot(3,1,3);
contourf(X1, X2, Y3);
title('硬件利用率');
xlabel('basic\_ic'); ylabel('basic\_oc');
colorbar;
sgtitle('目标函数等高线图');
saveas(gcf, '目标函数等高线图.png');

% 3. 3D散点图：三个目标函数
figure;
scatter3(Y1(:), Y2(:), Y3(:), 50, Y3(:), 'filled');
xlabel('Execution Time');
ylabel('Energy Consumption');
zlabel('Hardware Utilization');
title('目标函数3D散点图');
colorbar;
saveas(gcf, '目标函数3D散点图.png');

% 4. 平行坐标图：所有变量和目标函数
figure;
parallelcoords([X1(:), X2(:), repmat(fixed_vars, numel(X1), 1), Y1(:), Y2(:), Y3(:)], ...
    'Labels', {'basic\_ic', 'basic\_oc', 'basic\_oh', 'basic\_ow', 'basic\_rs', 'Time', 'Energy', 'Utilization'});
title('平行坐标图');
saveas(gcf, '平行坐标图.png');

% 5. 热图：basic_ic vs basic_oc 对硬件利用率的影响
figure;
heatmap(ic_range, oc_range, Y3);
title('硬件利用率热图');
xlabel('basic\_ic');
ylabel('basic\_oc');
saveas(gcf, '硬件利用率热图.png');

% 6. 箱线图：目标函数的分布
figure;
boxplot([Y1(:), Y2(:), Y3(:)], 'Labels', {'Time', 'Energy', 'Utilization'});
title('目标函数分布');
saveas(gcf, '目标函数箱线图.png');

% 7. 气泡图：执行时间 vs 能耗，气泡大小表示硬件利用率
figure;
scatter(Y1(:), Y2(:), 100*Y3(:), Y3(:), 'filled');
xlabel('Execution Time');
ylabel('Energy Consumption');
title('时间-能耗气泡图（大小表示利用率）');
colorbar;
saveas(gcf, '时间能耗气泡图.png');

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