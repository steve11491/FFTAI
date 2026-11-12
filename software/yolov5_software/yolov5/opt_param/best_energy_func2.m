% 能耗目标函数定义
function [energy_buff,energy_ddr] = best_energy_func2(x)
    global in_channels out_channels output_height output_width
    global kernel_height kernel_width stride dilation bus_width
    global block_ic block_oc Edram Ebuffer freq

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

    load_imap_buffer_byte = basic_iw * basic_ih * basic_ic;
    read_imap_buffer_byte = basic_ow * basic_oh * basic_rs * basic_ic * ceil(basic_oc / block_oc);
    load_weight_buff_byte = basic_rs * basic_ic * basic_oc;
    read_weight_buff_byte = basic_rs * basic_ic * basic_oc;
    load_bias_buff_byte = basic_oc * 2;
    read_bias_buff_byte = basic_oc * 2;
    read_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3;
    write_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3;
    store_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3;

    cal_number = num_rs * num_ic * num_ow * num_oh * num_oc;

    read_imap_buff_num = cal_number;
    read_weight_buff_num = cal_number;
    read_bias_buff_num = num_ow * num_oh * num_oc;
    read_omap_buff_num = (num_rs * num_ic - 1) * num_ow * num_oh * num_oc;
    write_omap_buff_num = (num_rs * num_ic) * num_ow * num_oh * num_oc;

    if num_ic == 0 && num_ow == 0 && num_oh == 0
        load_imap_num = 1;
    else
        load_imap_num = num_ic * num_ow * num_oh * num_oc;
    end

    if num_rs == 0 && num_ic == 0 && num_oc == 0
        load_weight_num = 1;
    elseif num_rs == 0 && num_ic == 0
        load_weight_num = num_oc;
    else
        load_weight_num = num_rs * num_ic * num_ow * num_oh * num_oc;
    end

    load_bias_num = num_ow * num_oh * num_oc;
    store_omap_num = num_ow * num_oh * num_oc;

    rw_buff_byte = read_imap_buff_num * read_imap_buffer_byte + ...
                   read_weight_buff_num * read_weight_buff_byte + ...
                   read_omap_buff_num * read_omap_buff_byte + ...
                   read_bias_buff_num * read_bias_buff_byte + ...
                   write_omap_buff_num * write_omap_buff_byte + ...
                   load_imap_num * load_imap_buffer_byte + ...
                   load_weight_num * load_weight_buff_byte + ...
                   load_bias_num * load_bias_buff_byte + ...
                   store_omap_num * store_omap_buff_byte;

    rw_ddr_byte = load_imap_num * load_imap_buffer_byte + ...
                  load_weight_num * load_weight_buff_byte + ...
                  load_bias_num * load_bias_buff_byte + ...
                  store_omap_num * store_omap_buff_byte;

    energy_buff = (rw_buff_byte * Ebuffer ) / 1e+12;  % 单位从PJ转成J
    energy_ddr = rw_ddr_byte * Edram / 1e+12;
end
