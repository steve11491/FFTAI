% 硬件利用率函数
function utilization = hardware_utilization(x)
    global block_ic block_oc bus_width
    
    basic_ic = x(1) * (bus_width/8);
    basic_oc = x(2) * (bus_width/8);
    
    utilization = (basic_ic / (ceil(basic_ic/block_ic) * block_ic)) * ...
                  (basic_oc / (ceil(basic_oc/(block_oc*2)) * block_oc * 2));
end