# imgpipe

`imgpipe` 是接入本课程 E12 双源码流程的图像处理项目：用 `stb_image` 解码内嵌的 64x64 PNG，转灰度后做整数 Sobel 边缘检测，输出边缘像素数。

```sh
make
./imgpipe
# value=1 edges=3242
make test
```

没有命令行参数，输出固定为一行 `value=<V> edges=<N>`，全部使用整数运算，不读取文件或网络。

## 结构

| 文件 | 作用 |
| --- | --- |
| `main.c` | 打印 `VALUE` 与 `helper()` 的返回值 |
| `helper.c` | `STB_IMAGE_IMPLEMENTATION`、解码、灰度、Sobel |
| `stb_image.h` | 上游库，版本与提交见 `UPSTREAM.md` |
| `sample_image.h` | 内嵌测试图（64x64 RGB PNG 字节数组） |
| `filter.h` | `EDGE_THRESHOLD` |
| `config.h` | `VALUE` |
| `extra.h` | `EDGE_DIVISOR`，目标提交起由 `helper.c` 使用 |
| `unused.h` | 预留，不被源码包含 |

`Makefile` 使用显式 `.o` 规则；`candidate.Dockerfile` 固定基础镜像摘要并安装 `build-essential` 和 `strace`，`Dockerfile.broken` 保留精简镜像缺构建工具的实验输入。

## E12 场景

目标提交让 `helper.c` 引入 `extra.h`，但 `Makefile` 的 `helper.o` 规则漏声明该头文件，构建检查应报告 `MISSING(helper.o, extra.h)`；补上依赖后，把 `extra.h` 的 `EDGE_DIVISOR` 从 1 改为 2，增量构建应重新编译并输出

```sh
./imgpipe
# value=1 edges=332
```

`e12-profile.json` 记录构建目标、预期输出和头文件变更。
