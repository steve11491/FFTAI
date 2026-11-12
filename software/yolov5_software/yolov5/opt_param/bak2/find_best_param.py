import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import random
import math
from mpl_toolkits.mplot3d import Axes3D

plt.rcParams['font.sans-serif'] = ['SimHei']  # 用来正常显示中文标签
plt.rcParams['axes.unicode_minus'] = False  # 用来正常显示负号
# 常量定义
omap_buff_depth = 2 ** 11
imap_buff_depth = 2 ** 11
weight_buff_depth = 2 ** 11
bus_width = 64
in_channels = 32
input_height = 40
input_width = 40
out_channels = 64
kernel_height = 3
kernel_width = 3
padding = (0, 0)
stride = (1, 1)
dilation = (1, 1)
output_width = (input_width + 2 * padding[1] - dilation[1] * (kernel_width - 1) - 1) // stride[1] + 1
output_height = (input_height + 2 * padding[0] - dilation[0] * (kernel_height - 1) - 1) // stride[0] + 1
Edram = 90
Ebuffer = 1
freq = 2e+8
block_ic = 2 ** 4
block_oc = 2 ** 4
count_max = 256


#####################################################
# 总计算时间最优解函数
#####################################################
def best_time_func(basic_ic, basic_oc, basic_oh, basic_ow, basic_rs):
    num_ow = math.ceil(output_width / basic_ow)  # 输出特征图宽度方向分块个数
    num_oh = math.ceil(output_height / basic_oh)  # 输出特征图高度方向分块个数
    num_oc = math.ceil(out_channels / basic_oc)  # 输出通道方向分块个数
    num_ic = math.ceil(in_channels / basic_ic)  # 输入通道方向分块个数
    num_rs = math.ceil(kernel_height * kernel_width / basic_rs)  # 卷积核大小方向分块个数

    basic_iw = (basic_ow - 1) * stride[1] + (kernel_width - 1) * dilation[1] + 1  # 计算得到的输入特征图宽度方向的分块大小
    basic_ih = (basic_oh - 1) * stride[0] + (kernel_height - 1) * dilation[0] + 1  # 计算得到的输入特征图高度方向的分块大小

    cal_time = basic_ow * basic_oh * basic_rs * \
               math.ceil(basic_ic / block_ic) * math.ceil(basic_oc / block_oc)  # 计算一次内存循环的时钟周期
    load_imap_time = basic_iw * basic_ih * math.ceil(basic_ic / (bus_width / 8)) * (
            math.ceil(basic_ic / (bus_width / 8)) / (
            math.ceil(basic_ic / (bus_width / 8)) + 3))  # 加载输入特征图的时间（没有outstanding的情况，3是握手时间）
    load_weight_time = basic_ic * basic_rs * math.ceil(basic_oc / (bus_width / 8)) * (
            math.ceil(basic_oc / (bus_width / 8)) / (
            math.ceil(basic_oc / (bus_width / 8)) + 3))  # 加载权重的时间（没有outstanding的情况，3是握手时间）
    write_omap_time = basic_ow * basic_oh * math.ceil(basic_oc / (bus_width / 8)) * (
            math.ceil(basic_oc / (bus_width / 8)) / (
            math.ceil(basic_oc / (bus_width / 8)) + 6))  # 写回omap的时间（没有outstanding的情况，7是握手时间）

    max_load_time = max(load_imap_time, load_weight_time)  # 流水线启动的第一个阶段的时间，这一阶段无法开始计算
    max_exe_time = max(cal_time, load_imap_time, load_weight_time, write_omap_time)  # 每个阶段的执行时间

    cal_number = num_rs * num_ic * num_ow * num_oh * num_oc  # 计算内层循环的次数
    # 总计算时间为：流水线启动的第一个阶段时间(max_load_time) + cal_number个中间阶段时间 + 流水线最后完成写回最后一个omap的时间
    max_exe_time = max_load_time + cal_number * max_exe_time + write_omap_time

    # print("the max_exe_time:", max_exe_time)
    return max_exe_time  # 最小化


#####################################################
# 目标函数（能效比）
# Energy: 硬件系统计算卷积层的功耗
# performance: 硬件系统计算卷积层的算力
# ppa: # 硬件系统能效比
#####################################################
def best_energy_func(basic_ic, basic_oc, basic_oh, basic_ow, basic_rs):
    num_ow = math.ceil(output_width / basic_ow)  # 输出特征图宽度方向分块个数
    num_oh = math.ceil(output_height / basic_oh)  # 输出特征图高度方向分块个数
    num_oc = math.ceil(out_channels / basic_oc)  # 输出通道方向分块个数
    num_ic = math.ceil(in_channels / basic_ic)  # 输入通道方向分块个数
    num_rs = math.ceil(kernel_height * kernel_width / basic_rs)  # 卷积核大小方向分块个数

    basic_iw = (basic_ow - 1) * stride[1] + (kernel_width - 1) * dilation[1] + 1  # 计算得到的输入特征图宽度方向的分块大小
    basic_ih = (basic_oh - 1) * stride[0] + (kernel_height - 1) * dilation[0] + 1  # 计算得到的输入特征图高度方向的分块大小

    load_imap_buffer_byte = basic_iw * basic_ih * basic_ic  # 从ddr读的imap bytes
    read_imap_buffer_byte = basic_ow * basic_oh * basic_rs * basic_ic * math.ceil(
        basic_oc / block_oc)  # 计算模块读取imap buff的bytes

    load_weight_buff_byte = basic_rs * basic_ic * basic_oc  # 从ddr读的weight bytes
    read_weight_buff_byte = basic_rs * basic_ic * basic_oc  # 计算模块读取weight buff的bytes

    load_bias_buff_byte = basic_oc * 2  # 从ddr读的bias bytes
    read_bias_buff_byte = basic_oc * 2  # 计算模块读取bias buff的bytes
    read_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3  # 读omap buff的byte
    write_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3  # 写omap buff的byte
    store_omap_buff_byte = basic_ow * basic_oh * basic_oc * 3  # 写回ddr的byte

    cal_number = num_rs * num_ic * num_ow * num_oh * num_oc  # 计算内层循环的次数

    read_imap_buff_num = cal_number  # 计算模块加载imap buff的次数
    read_weight_buff_num = cal_number  # 计算模块加载weight buff的次数
    read_bias_buff_num = num_ow * num_oh * num_oc  # 计算模块加载bias buff的次数
    read_omap_buff_num = (num_rs * num_ic - 1) * num_ow * num_oh * num_oc  # 计算模块读bias buff的次数 （-1是因为第一次读bias buff）
    write_omap_buff_num = (num_rs * num_ic) * num_ow * num_oh * num_oc  # 计算模块写omap buff的次数

    # 从ddr加载imap的次数
    if num_ic == 0 and num_ow == 0 and num_oh == 0:
        load_imap_num = 1  # 如果缓存能存下所有特征图，则后续都不需要加载
    else:
        load_imap_num = num_ic * num_ow * num_oh * num_oc

    # 从ddr加载weight的次数
    if num_rs == 0 and num_ic == 0 and num_oc == 0:
        load_weight_num = 1  # (如果缓存存下所有权重，则后续都不需要加载)
    elif num_rs == 0 and num_ic == 0:
        load_weight_num = num_oc  # 如果缓存能存下输入通道ic_num分块的一整个cube，则同属于一个ic_num的不同wh分块的imap可以共用这个权重,
        # 只有当imap迭代到w和h最后的时候才发起下一次传输
    else:
        load_weight_num = num_rs * num_ic * num_ow * num_oh * num_oc

    load_bias_num = num_ow * num_oh * num_oc  # 从ddr加载bias的次数
    store_omap_num = num_ow * num_oh * num_oc  # 将omap从buff写回ddr的次数

    # 读写buff的总byte数(包括计算模型读写、从ddr写入buff、从buff读出到ddr的bytes)
    rw_buff_byte = read_imap_buff_num * read_imap_buffer_byte + \
                   read_weight_buff_num * read_weight_buff_byte + \
                   read_omap_buff_num * read_omap_buff_byte + \
                   read_bias_buff_num * read_bias_buff_byte + \
                   write_omap_buff_num * write_omap_buff_byte + \
                   load_imap_num * load_imap_buffer_byte + \
                   load_weight_num * load_weight_buff_byte + \
                   load_bias_num * load_bias_buff_byte + \
                   store_omap_num * store_omap_buff_byte

    # 读写ddr的总byte数(包括从ddr读到buff和从buff写回到ddr的bytes)
    rw_ddr_byte = load_imap_num * load_imap_buffer_byte + \
                  load_weight_num * load_weight_buff_byte + \
                  load_bias_num * load_bias_buff_byte + \
                  store_omap_num * store_omap_buff_byte

    #####################################################
    # 目标函数
    # Mbuffer: 访问片上缓存的次数
    # Mdram: 访问片外缓存的次数
    # Energy: 硬件系统计算卷积层的功耗
    # performance: 硬件系统计算卷积层的算力
    #####################################################

    Energy = (rw_buff_byte * Ebuffer + rw_ddr_byte * Edram) / 1e+12  # 单位从PJ转成J
    performance = 2 * block_ic * block_oc * 2 * freq  # GOPS性能，这里block_oc*2是因为int8,2倍效率
    ppa = performance / Energy  # 硬件系统能效比

    return -ppa  # 返回负值，这里是最大化，目标函数要最小化


def initialize_population(pop_size, gene_bounds):
    population = []
    for _ in range(pop_size):
        chromosome = [random.randint(bound[0], bound[1]) for bound in gene_bounds]
        chromosome = repair(chromosome)
        population.append(chromosome)
    return population


def fitness_function(chromosome, w1, w2):
    x1, x2, x3, x4, x5 = chromosome
    f1 = best_time_func(x1, x2, x3, x4, x5)
    f2 = best_energy_func(x1, x2, x3, x4, x5)
    return w1 * f1 + w2 * f2


def selection(population, fitness_values):
    total_fitness = sum(fitness_values)
    selection_probs = [f / total_fitness for f in fitness_values]
    selected_indices = np.random.choice(len(population), size=len(population), p=selection_probs)
    return [population[i] for i in selected_indices]


def crossover(parent1, parent2, crossover_rate):
    if random.random() < crossover_rate:
        crossover_point = random.randint(1, len(parent1) - 1)
        child1 = parent1[:crossover_point] + parent2[crossover_point:]
        child2 = parent2[:crossover_point] + parent1[crossover_point:]
        return child1, child2
    return parent1, parent2


def mutation(chromosome, mutation_rate, gene_bounds):
    mutated_chromosome = chromosome.copy()
    for i in range(len(mutated_chromosome)):
        if random.random() < mutation_rate:
            mutated_chromosome[i] = random.randint(gene_bounds[i][0], gene_bounds[i][1])
    return mutated_chromosome


def repair(chromosome):
    x1, x2, x3, x4, x5 = chromosome
    # 调整x1和x2为bus_width/8的倍数
    x1 = max(bus_width // 8, round(x1 / (bus_width / 8)) * (bus_width // 8))
    x2 = max(bus_width // 8, round(x2 / (bus_width / 8)) * (bus_width // 8))

    # 检查并调整缓冲区容量约束
    while x4 * x3 * math.ceil(x2 / (2 * block_oc)) >= omap_buff_depth:
        x4 = max(1, x4 - 1)
    while x1 * x5 * math.ceil(x2 / (2 * block_oc)) >= weight_buff_depth:
        x5 = max(1, x5 - 1)

    basic_iw = (x4 - 1) * stride[1] + (kernel_width - 1) * dilation[1] + 1
    basic_ih = (x3 - 1) * stride[0] + (kernel_height - 1) * dilation[0] + 1
    while basic_iw * basic_ih * math.ceil(x1 / (2 * block_ic)) >= imap_buff_depth:
        x1 = max(bus_width // 8, x1 - bus_width // 8)

    return [x1, x2, x3, x4, x5]


def genetic_algorithm(pop_size, gene_bounds, generations, crossover_rate, mutation_rate, w1, w2):
    population = initialize_population(pop_size, gene_bounds)
    best_fitness_history = []
    avg_fitness_history = []
    best_solution_history = []

    for generation in range(generations):
        fitness_values = [fitness_function(chrom, w1, w2) for chrom in population]
        best_fitness = min(fitness_values)
        avg_fitness = sum(fitness_values) / len(fitness_values)
        best_solution = population[fitness_values.index(best_fitness)]

        best_fitness_history.append(best_fitness)
        avg_fitness_history.append(avg_fitness)
        best_solution_history.append(best_solution)

        new_population = selection(population, fitness_values)
        new_population = [crossover(new_population[i], new_population[i + 1], crossover_rate)
                          for i in range(0, len(new_population), 2)]
        new_population = [item for sublist in new_population for item in sublist]
        new_population = [mutation(chrom, mutation_rate, gene_bounds) for chrom in new_population]
        new_population = [repair(chrom) for chrom in new_population]

        population = new_population

        if generation % 10 == 0:
            print(f"世代 {generation}: 最佳适应度 = {best_fitness}")

    return best_solution_history, best_fitness_history, avg_fitness_history


# 主函数
def main():
    pop_size = 200
    gene_bounds = [
        (1, min(in_channels, count_max)),
        (1, min(out_channels, count_max)),
        (1, min(output_height, count_max)),
        (1, min(output_width, count_max)),
        (1, min(kernel_height * kernel_width, count_max))
    ]
    generations = 500
    crossover_rate = 0.8
    mutation_rate = 0.05
    w1, w2 = 0, 0.6

    best_solution_history, best_fitness_history, avg_fitness_history = genetic_algorithm(
        pop_size, gene_bounds, generations, crossover_rate, mutation_rate, w1, w2)

    # 可视化结果
    visualize_results(best_solution_history, best_fitness_history, avg_fitness_history)

    # 保存最终结果
    save_final_results(best_solution_history[-1], best_fitness_history[-1])


def visualize_results(best_solution_history, best_fitness_history, avg_fitness_history):
    # 绘制适应度历史
    plt.figure(figsize=(12, 6))
    plt.plot(best_fitness_history, label='最佳适应度')
    plt.plot(avg_fitness_history, label='平均适应度')
    plt.xlabel('世代')
    plt.ylabel('适应度值')
    plt.title('遗传算法优化过程')
    plt.legend()
    plt.grid(True)
    plt.savefig('fitness_history.png', dpi=300)
    plt.show()

    # 绘制决策变量历史
    variable_names = ['basic_ic', 'basic_oc', 'basic_oh', 'basic_ow', 'basic_rs']
    best_solution_history = np.array(best_solution_history)

    plt.figure(figsize=(15, 10))
    for i in range(5):
        plt.subplot(2, 3, i + 1)
        plt.plot(best_solution_history[:, i])
        plt.xlabel('世代')
        plt.ylabel('值')
        plt.title(f'{variable_names[i]} 的变化')
        plt.grid(True)
    plt.tight_layout()
    plt.savefig('variable_history.png', dpi=300)
    plt.show()

    # 绘制3D散点图
    fig = plt.figure(figsize=(12, 8))
    ax = fig.add_subplot(111, projection='3d')
    x = best_solution_history[:, 0]
    y = best_solution_history[:, 1]
    z = best_fitness_history
    scatter = ax.scatter(x, y, z, c=z, cmap='viridis')
    ax.set_xlabel('basic_ic')
    ax.set_ylabel('basic_oc')
    ax.set_zlabel('适应度值')
    ax.set_title('解空间探索')
    plt.colorbar(scatter)
    plt.savefig('solution_space.png', dpi=300)
    plt.show()


def save_final_results(best_solution, best_fitness):
    results = {
        '参数': ['basic_ic', 'basic_oc', 'basic_oh', 'basic_ow', 'basic_rs', '最佳适应度'],
        '值': best_solution + [best_fitness]
    }
    df = pd.DataFrame(results)
    df.to_csv('optimization_results.csv', index=False, encoding='utf-8-sig')
    print("最终结果已保存到 optimization_results.csv")


if __name__ == "__main__":
    main()
