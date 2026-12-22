---
title: YOLOv7 与 YOLO11 在 RK3588 上的部署与多线程优化
date: 2025-07-27
tags: YOLOv7, YOLO11, RK3588, RKNN, Edge AI
---

![RK3588S 开发板](assets/rk3588s.jpg)

这篇记录在 RK3588 / RK3588S 上部署 YOLOv7 与 YOLO11 并做多线程优化的实操步骤。板端局域网直连调试和 NPU 状态查看两边通用；具体部署路径不同——YOLOv7 走的是主机端用 `rknn-toolkit2 1.5.2` 转模型 + 板端 C++ 多线程推理，YOLO11 则是直接在板端配 Conda 环境并用 `rknn-toolkit2 2.3.0` 完成转换与推理。

## 通用准备：局域网调试与 NPU 状态查看

### 网线直连与共享网络

用网线直连笔记本的以太网口与 RK3588 的以太网口，在 Windows 上开启“Internet 连接共享”(ICS)，把 Wi-Fi 共享到以太网：

- 右键 Wi-Fi → 属性 → 切换到“共享”选项卡
- 勾选“允许其他网络用户通过此计算机的 Internet 连接来连接”

设置完成后，只要 RK3588 端 `sshd` 正在运行、网线直连且拿到了 `192.168.137.x` 地址，就可以直接在终端或 VS Code Remote-SSH 里用 `ssh 用户名@192.168.137.x` 连接。

如果需要手动补网段，可以在板端执行：

```bash
sudo ip addr add 192.168.137.3/24 dev eth0
```

### 常用 NPU 调试命令

查看 NPU 驱动版本：

```bash
cat /sys/kernel/debug/rknpu/driver_version
```

查看实时 NPU 占用：

```bash
sudo watch -n 1 "cat /sys/kernel/debug/rknpu/load"
```

## YOLOv7 部署（C++ 多线程，rknn-toolkit2 1.5.2）

这一套方案基于 [leafqycc/rknn-cpp-Multithreading](https://github.com/leafqycc/rknn-cpp-Multithreading) 修改：

- 8 个并行线程 + 8 个模型实例并行，同时处理 8 帧
- 支持摄像头 / 视频文件实时视频流
- 支持 RTMP / RTSP 推流
- 支持 GPIO + 串口，满足高帧率实时处理需求

### 主机端：数据准备、训练与模型转换

如果是自建数据集，先用 `labelimg` 标注图片，标注前在 `predefined_classes.txt` 里把各个类别写好。标注完成后，将数据集放入对应的 `data` 目录，并按实际类别和路径修改训练代码中的 `data/*.yaml` 配置文件。

训练在 Docker 容器里进行（宿主机 `file` 目录下的 `code`、`data`、`rknn` 分别挂载存放训练代码、数据集与转换工具）：

```bash
docker attach yolov7
```

训练与恢复训练：

```bash
# 开始训练
python train.py --data data/VisDrone.yaml --name yolov7-vis2019

# 恢复训练
python train.py --resume
# 或指定权重恢复
python train.py --resume runs/train/yolov7-vis2019/weights/last.pt
```

将 `best.pt` 导出为 ONNX：

```bash
python export.py --rknpu rk3588 --weight ./runs/train/yolov7-vis2019/weights/best.pt
```

ONNX 转 RKNN 需要使用特定版本的 `rknn-toolkit2 1.5.2`（[airockchip/rknn-toolkit2 at v1.5.2](https://github.com/airockchip/rknn-toolkit2/tree/v1.5.2)）：

```bash
conda activate rknntoolkit
pip install rknn_toolkit2-1.5.2+b642f30c-cp36-cp36m-linux_x86_64.whl
```

然后在 `file/rknn/rknn_model_zoo/examples/yolov7/python` 下执行转换：

```bash
python convert.py ../model/best.onnx rk3588
```

### 板端：环境配置与启动

```bash
# 赋予整个文件夹执行权限
sudo chmod -R +x /home/orangepi/rknn-cpp-Multithreading-yolov7-1.5.2

# 安装依赖
sudo apt-get update
sudo apt install cmake gstreamer1.0-rtsp libopencv-dev

# 增强性能
sudo ./performance.sh

# 配置自启动
mv detect.desktop ../.config/autostart/
```

手动启动推理：

```bash
./start.sh
```

### 更换模型后的修改与重编译

后处理逻辑分布在两个文件里：`postprocess.h` 定义了解析和翻译神经网络原始输出的规则与工具，`postprocess.cc` 是对应的具体实现。

换新模型时需要按顺序做以下修改：

1. 将转换好的 `.rknn` 模型拷贝到部署代码的 `model/RK3588` 文件夹中，同时参照 `model` 文件夹下的文本格式编写类别信息文件。
2. 修改 `include/postprocess.h` 中的 `OBJ_CLASS_NUM`（类别数），以及 `src/postprocess.cc` 中的 `LABEL_NALE_TXT_PATH`（类别信息文本路径）。
3. 换新模型时输出的锚点通常会变化，记得同步修改 `src/postprocess.cc` 中的锚点数组（`RK_anchors`）：

![修改 postprocess.cc 中的锚点数组](assets/20250805145902420.png)

4. 修改完成后重新编译：

```bash
./build-linux_RK3588.sh
```

## YOLO11 部署（板端 Conda 环境，rknn-toolkit2 2.3.0）

参考项目：[leafqycc/rknn-multi-threaded](https://github.com/leafqycc/rknn-multi-threaded)。这一套直接在 RK3588 / RK3588S 板端配置 Anaconda 环境并完成转换与运行。

### 板端 Anaconda 与 Python 环境

安装 Anaconda：

```bash
cd ~
wget --user-agent="Mozilla" https://mirrors.tuna.tsinghua.edu.cn/anaconda/archive/Anaconda3-2024.10-1-Linux-aarch64.sh
sh Anaconda3-2024.10-1-Linux-aarch64.sh
# 如果不能使用 conda 命令，在环境变量最后加上
nano ~/.bashrc
export PATH=/home/orangepi/anaconda3/bin:$PATH
source ~/.bashrc
```

创建并激活 `yolo11` 环境：

```bash
conda create -y -n yolo11 python=3.10
conda activate yolo11
```

### 模型获取

可以直接在板端下载官方预转换的 ONNX 模型，也可以用服务器训练后导出的模型：

```bash
# yolo11n
wget https://ftrg.zbox.filez.com/v2/delivery/data/95f00b0fc900458ba134f8b180b3f7a1/examples/yolo11/yolo11n.onnx
# yolo11s
wget https://ftrg.zbox.filez.com/v2/delivery/data/95f00b0fc900458ba134f8b180b3f7a1/examples/yolo11/yolo11s.onnx
# yolo11m
wget https://ftrg.zbox.filez.com/v2/delivery/data/95f00b0fc900458ba134f8b180b3f7a1/examples/yolo11/yolo11m.onnx
```

### 安装 rknn-toolkit2 2.3.0 与运行环境

先在板端升级 CMake 版本：

```bash
conda install -c conda-forge cmake=3.25.*
```

克隆并安装 `rknn-toolkit2` 与 `rknn-toolkit-lite2`（`v2.3.0`），同时把 runtime 里的可执行文件和动态库复制到系统标准路径中，方便系统识别和调用：

```bash
git clone --branch v2.3.0 https://github.com/airockchip/rknn-toolkit2.git
cd rknn-toolkit2/packages/arm64

conda activate yolo11
pip install -r arm64_requirements_cp310.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install rknn_toolkit2-2.3.0-cp310-cp310-manylinux_2_17_aarch64.manylinux2014_aarch64.whl

cd ~/rknn-toolkit2/rknn-toolkit-lite2/packages
pip install rknn_toolkit_lite2-2.3.0-cp310-cp310-manylinux_2_17_aarch64.manylinux2014_aarch64.whl

cd ~/rknn-toolkit2/rknpu2/runtime/Linux/rknn_server/aarch64/usr/bin
sudo cp * /usr/bin/
cd ~/rknn-toolkit2/rknpu2/runtime/Linux/librknn_api/aarch64
sudo cp * /usr/lib/
```

> 务必检查安装的 `torch` 版本是否等于 `1.13.1`，版本不对会报错：

```bash
pip install torch==1.13.1 -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 板端 ONNX 转 RKNN 与示例运行

克隆官方 Model Zoo 仓库：

```bash
git clone https://github.com/airockchip/rknn_model_zoo.git
```

将 ONNX 模型放到 `rknn_model_zoo/examples/yolo11/model` 目录后执行转换：

```bash
cd rknn_model_zoo/examples/yolo11/python
python convert.py ../model/best.onnx rk3588  # model 文件夹会得到 yolo11.rknn
```

运行板端示例代码验证：

```bash
python yolo11.py --model_path ../model/yolo11.rknn --target rk3588 --img_show
```
