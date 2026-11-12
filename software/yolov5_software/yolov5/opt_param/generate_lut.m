% 通用参数
x_float = -10:0.01:10;
x_int8 = -128:1:127;
Zero_point_in = -11;
Scale_in = 0.6107970476150513;
Scale_out = 0.33096641302108765;
Zero_point_out = -127;

% LUT生成函数
generate_LUT = @(f,x) round(f((x - Zero_point_in) * Scale_in) / Scale_out + Zero_point_out);
silu = @(x) x*1 ./ (1 + exp(-x));
LUT_sigmoid = generate_LUT(silu,x_int8);

figure('Position',[308,304,1384,568]);
subplot(2,1,1);
plot(x_float, silu(x_float), 'LineWidth', 2);
title('Silu: Original Function', 'FontWeight', 'bold');
xlabel('x'); ylabel('f(x)');

subplot(2,1,2);
plot(x_int8, LUT_sigmoid, 'LineWidth', 2);
title('Silu: LUT', 'FontWeight', 'bold');
xlabel('x (int8)'); ylabel('LUT(x)');
saveas(gcf, 'silu.png');
%%
% % 1. Sigmoid函数
% sigmoid = @(x) 1 ./ (1 + exp(-x));
% LUT_sigmoid = generate_LUT(sigmoid);
% 
% figure;
% subplot(2,1,1);
% plot(x_float, sigmoid(x_float));
% title('Sigmoid: Original Function');
% xlabel('x'); ylabel('f(x)');
% 
% subplot(2,1,2);
% plot(x_int8, LUT_sigmoid);
% title('Sigmoid: LUT');
% xlabel('x (int8)'); ylabel('LUT(x)');
% 
% % 2. Tanh函数
% tanh_func = @(x) tanh(x);
% LUT_tanh = generate_LUT(tanh_func);
% 
% figure;
% subplot(2,1,1);
% plot(x_float, tanh_func(x_float));
% title('Tanh: Original Function');
% xlabel('x'); ylabel('f(x)');
% 
% subplot(2,1,2);
% plot(x_int8, LUT_tanh);
% title('Tanh: LUT');
% xlabel('x (int8)'); ylabel('LUT(x)');
% 
% % 3. ReLU函数
% relu = @(x) max(0, x);
% LUT_relu = generate_LUT(relu);
% 
% figure;
% subplot(2,1,1);
% plot(x_float, relu(x_float));
% title('ReLU: Original Function');
% xlabel('x'); ylabel('f(x)');
% 
% subplot(2,1,2);
% plot(x_int8, LUT_relu);
% title('ReLU: LUT');
% xlabel('x (int8)'); ylabel('LUT(x)');
% 
% % 4. Leaky ReLU函数
% leaky_relu = @(x) max(0.01*x, x);
% LUT_leaky_relu = generate_LUT(leaky_relu);
% 
% figure;
% subplot(2,1,1);
% plot(x_float, leaky_relu(x_float));
% title('Leaky ReLU: Original Function');
% xlabel('x'); ylabel('f(x)');
% 
% subplot(2,1,2);
% plot(x_int8, LUT_leaky_relu);
% title('Leaky ReLU: LUT');
% xlabel('x (int8)'); ylabel('LUT(x)');
% 
% % 5. ELU函数
% alpha = 1.0;
% elu = @(x) (x >= 0) .* x + (x < 0) .* (alpha * (exp(x) - 1));
% LUT_elu = generate_LUT(elu);
% 
% figure;
% subplot(2,1,1);
% plot(x_float, elu(x_float));
% title('ELU: Original Function');
% xlabel('x'); ylabel('f(x)');
% 
% subplot(2,1,2);
% plot(x_int8, LUT_elu);
% title('ELU: LUT');
% xlabel('x (int8)'); ylabel('LUT(x)');


% 定义浮点输入范围
x_float = -10:0.01:10;

% 定义激活函数
sigmoid = @(x) 1 ./ (1 + exp(-x));
tanh_func = @(x) tanh(x);
relu = @(x) max(0, x);
leaky_relu = @(x) max(0.01*x, x);
alpha = 1.0;
elu = @(x) (x >= 0) .* x + (x < 0) .* (alpha * (exp(x) - 1));
silu = @(x) x .* sigmoid(x);  % SiLU (Swish) 函数

% 创建一个2x3的子图布局
figure('Position', [100, 100, 1200, 800]);

% 定义线条宽度
lineWidth = 2;

% 1. Sigmoid
subplot(2, 3, 1);
plot(x_float, sigmoid(x_float), 'LineWidth', lineWidth);
title('Sigmoid', 'FontWeight', 'bold');
xlabel('x'); ylabel('f(x)');
grid on;

% 2. Tanh
subplot(2, 3, 2);
plot(x_float, tanh_func(x_float), 'LineWidth', lineWidth);
title('Tanh', 'FontWeight', 'bold');
xlabel('x'); ylabel('f(x)');
grid on;

% 3. ReLU
subplot(2, 3, 3);
plot(x_float, relu(x_float), 'LineWidth', lineWidth);
title('ReLU', 'FontWeight', 'bold');
xlabel('x'); ylabel('f(x)');
grid on;

% 4. Leaky ReLU
subplot(2, 3, 4);
plot(x_float, leaky_relu(x_float), 'LineWidth', lineWidth);
title('Leaky ReLU', 'FontWeight', 'bold');
xlabel('x'); ylabel('f(x)');
grid on;

% 5. ELU
subplot(2, 3, 5);
plot(x_float, elu(x_float), 'LineWidth', lineWidth);
title('ELU', 'FontWeight', 'bold');
xlabel('x'); ylabel('f(x)');
grid on;

% 6. SiLU
subplot(2, 3, 6);
plot(x_float, silu(x_float), 'LineWidth', lineWidth);
title('SiLU (Swish)', 'FontWeight', 'bold');
xlabel('x'); ylabel('f(x)');
grid on;

% 调整子图之间的间距
sgtitle('Activation Functions', 'FontWeight', 'bold', 'FontSize', 16);

% 调整图形以确保所有标签都可见
set(gcf, 'Units', 'Normalized', 'OuterPosition', [0, 0.04, 1, 0.96]);

% 保存图片
saveas(gcf, 'activation_functions.png');
saveas(gcf, 'activation_functions.fig');