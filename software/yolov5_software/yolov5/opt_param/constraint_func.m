
% 约束函数定义
function [c, ceq] = constraint_func(x)
    global omap_buff_depth weight_buff_depth imap_buff_depth
    global kernel_height kernel_width stride dilation
    global block_ic block_oc bus_width
    acc_buff_depth = 2^10;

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
    c4 = basic_ow * basic_oh - acc_buff_depth;
    
    % 新增硬件利用率约束
%     utilization = (basic_ic / (ceil(basic_ic/block_ic) * block_ic)) * ...
%                   (basic_oc / (ceil(basic_oc/(block_oc*2)) * block_oc * 2));
%     c5 = 0.6 - utilization;  % 假设我们要求硬件利用率至少为60%
%     
%     c = [c1; c2; c3; c4; c5];
    c = [c1; c2; c3; c4];
    
    ceq = [];
end