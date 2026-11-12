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
               ceil(basic_ic / block_ic) * ceil(basic_oc / (block_oc*2)) +block_ic+ basic_ow * basic_oh;
    
    if num_ic==1 && num_ow==1
        load_imap_tx_num = 1;
    elseif num_ic==1
        load_imap_tx_num = basic_ih;
    else 
        load_imap_tx_num = basic_ih*basic_iw;
    end
    if num_oc==1 && num_ic==1
        load_weight_tx_num = basic_rs;
    elseif num_oc==1 
        load_weight_tx_num = basic_rs;
    else 
        load_weight_tx_num = basic_rs*basic_ic;
    end
    
    if num_oc==1 && num_ow==1
        write_omap_tx_num = 1;
    elseif num_oc==1 
        write_omap_tx_num = basic_oh;
    else 
        write_omap_tx_num = basic_oh*basic_iw;
    end
    
    
    %     load_imap_time = basic_iw * basic_ih *  (ceil(basic_ic / (bus_width / 8)) + 7);
    %     load_weight_time = basic_ic * basic_rs * (ceil(basic_oc / (bus_width / 8)) + 6);
    %     write_omap_time = basic_ow * basic_oh * (ceil(basic_oc / (bus_width / 8)) + 3);

    load_imap_time = basic_iw * basic_ih *  (ceil(basic_ic / (bus_width / 8)))+load_imap_tx_num*6;
    load_weight_time = basic_ic * basic_rs * (ceil(basic_oc / (bus_width / 8)) )+load_weight_tx_num*6;
    write_omap_time = basic_ow * basic_oh * (ceil(basic_oc / (bus_width / 8)))+write_omap_tx_num*3;

    max_load_time = max(load_imap_time, load_weight_time);
    
    if num_rs == 0 && num_ic == 0 && num_oc == 0
        if num_ic == 0 && num_ow == 0 && num_oh == 0
            max_exe_time = max([cal_time, write_omap_time]);
        else
            max_exe_time = max([cal_time, load_imap_time, write_omap_time]);
        end
    elseif num_rs == 0 && num_ic == 0
        if num_ic == 0 && num_ow == 0 && num_oh == 0
            max_exe_time = max([cal_time, load_weight_time, write_omap_time]);
        else
            max_exe_time = max([cal_time, load_imap_time,load_weight_time, write_omap_time]);
        end
    else
        if num_ic == 0 && num_ow == 0 && num_oh == 0
            max_exe_time = max([cal_time, load_weight_time, write_omap_time]);
        else
            max_exe_time = max([cal_time, load_imap_time,load_weight_time, write_omap_time]);
        end
    end
%     max_exe_time = max([cal_time, load_imap_time, load_weight_time, write_omap_time]);

    cal_number = num_rs * num_ic * num_ow * num_oh * num_oc;
    max_exe_time = max_load_time + cal_number * max_exe_time + write_omap_time;

    time = max_exe_time / freq;
end