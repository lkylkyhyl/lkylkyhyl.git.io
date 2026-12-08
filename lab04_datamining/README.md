# 大数据实验四：并行化数据挖掘算法设计（Spark RDD SON / Apriori）

本项目为山东大学《大数据管理与分析》课程实验四：**并行化数据挖掘算法设计**。基于公开超市购物篮事务数据集（`groceries.csv`，9,835 条交易记录、169 种商品），分别在单机环境下实现非并行化 **Apriori** 算法，在 Linux 伪分布式 YARN 集群下实现 **Apache Spark RDD 两阶段并行化 SON（Savasere-Omiecinski-Navathe）算法**，完成频繁项集与关联规则挖掘，并严格验证两者结果的字节级 100% 一致性。

---

## 一、目录结构

```text
lab04_datamining/
├── 202400390065-侯亚琳-实验四.docx    # 实验报告 Word 原稿（宋体、小四号、1.25 倍行距）
├── 202400390065-侯亚琳-实验四.pdf     # 实验报告终稿 PDF（不超过 8 页）
├── data/
│   └── groceries.csv                  # 9,835 条真实零售购物篮交易记录（169 种商品）
├── src/
│   ├── apriori_local.py               # 单机非并行化 Apriori 频繁项集与关联规则挖掘源码
│   └── son_apriori_spark.py           # Spark RDD 两阶段并行化 SON/Apriori 挖掘源码
├── scripts/
│   ├── start_hadoop.sh                # 启动 HDFS/YARN 守护进程并等待退出安全模式
│   ├── run_spark_son.sh               # 一键上传 HDFS、运行单机与 Spark YARN 对比并校验
│   ├── verify_consistency.py          # 独立暴力枚举真值校验与字节级一致性比对脚本
│   ├── generate_charts.py             # 基于真实挖掘结果绘制统计图表
│   └── build_report.py                # 依据实测证据自动化生成 DOCX/PDF 实验报告
├── results/
│   ├── environment.txt                # 虚拟机硬件与软件版本快照
│   ├── yarn_apps.json                 # YARN ResourceManager REST API 作业状态记录
│   ├── verification.json              # 一致性比对与独立校验摘要
│   ├── local/                         # 单机非并行 Apriori 输出（frequent_itemsets.tsv 等）
│   └── spark/                         # Spark SON 本地与 HDFS 归并输出
├── logs/
│   ├── local_apriori.log              # 单机运行日志
│   ├── spark_son.log                  # Spark on YARN 提交与执行完整日志
│   ├── hdfs_input.log                 # HDFS 输入文件详情
│   ├── hdfs_output_ls.log             # HDFS 分布式输出目录列表
│   ├── consistency_diff.log           # Linux diff -s 与 sha256sum 校验日志
│   └── verification.log               # 一致性自动验证日志
└── screenshots/
    ├── yarn_app_detail.png            # YARN Web 界面作业成功截图（SUCCEEDED）
    ├── yarn_apps.png                  # YARN 集群应用列表截图
    ├── hdfs_overview.png              # HDFS 集群健康状态概览截图
    ├── hdfs_explorer.png              # HDFS 目录浏览器输入/输出截图
    ├── terminal_consistency.png       # Linux 终端 diff/sha256sum/校验输出截图
    ├── fig_itemsets_summary.png       # 各阶频繁项集分布与 Top 12 单品图表
    └── fig_association_rules.png      # 关联规则散点图与高提升度 Top 10 图表
```

---

## 二、算法架构与一致性保障

```mermaid
flowchart TD
    D["HDFS: /user/sasuke/lab4/input/groceries.csv (N=9835)"] --> P["RDD 切分为 P=4 个分区 (baskets_rdd)"]
    P --> S1["SON 阶段一: mapPartitions 局部 Apriori (局部阈值 floor(s * n_i))"]
    S1 --> U["distinct() 归并去重 -> 1,840 个全局候选超集"]
    U --> BC["sc.broadcast() 广播按长度与首项索引的候选集"]
    P --> S2["SON 阶段二: mapPartitions 统计候选命中频数"]
    BC --> S2
    S2 --> R["reduceByKey(add) + filter(count >= 50) -> 1,001 个频繁项集"]
    R --> AR["精确整数比值计算 Sup/Conf/Lift -> 487 条关联规则"]
    AR --> OUT["写入 HDFS (frequent_itemsets & association_rules) 与本地 TSV"]
```

1. **统一预处理**：两端均执行去首尾空白、篮内去重与字典序规范化；
2. **零漏检理论保障**：局部阈值采用 $\max(1, \lfloor s \cdot n_i \rfloor)$，由鸽巢原理确保任意全局频繁项集必至少在一个分区局部频繁；
3. **字节级 100% 一致**：阶段二全程采用精确整数计数，规则指标以整数频数比值计算并格式化至 10 位小数，结合固定多键排序，最终与单机版本实现完全一致。

---

## 三、运行环境与复现命令

- **操作系统**：Ubuntu 22.04.5 LTS（Linux 6.8.0-138-generic）
- **Java / Python**：OpenJDK 1.8.0_504 / Python 3.10.12
- **Hadoop / Spark**：Apache Hadoop 3.3.6（伪分布式 HDFS + YARN）/ Apache Spark 3.5.3（YARN Client 模式）

```bash
bash scripts/start_hadoop.sh
bash scripts/run_spark_son.sh
```

---

## 四、实验实测核心结果

- **参数设置**：`min_support = 0.005`（最小频数 50），`min_confidence = 0.30`
- **挖掘规模**：共发现 **1,001** 个频繁项集（1-项集 120、2-项集 605、3-项集 264、4-项集 12）与 **487** 条强关联规则
- **YARN 作业 ID**：`application_1796696230181_0001`（`FinalStatus: SUCCEEDED`）
- **SHA-256 一致性校验**：
  - `frequent_itemsets.tsv`：`0d5b235a33e1138847b9478174a67bb82b25b9a6bfef3a639d46b6f946db099a`（单机 / Spark / HDFS 完全一致）
  - `association_rules.tsv`：`af3d2cd190b3c24ad70971989a8b9a42a1f973798741f3ecc751cac7f06bd1fd`（单机 / Spark / HDFS 完全一致）

---

## 五、作者信息

- **姓名**：侯亚琳（学号：202400390065）
- **班级**：人工智能2班
- **邮箱**：2070575920@qq.com
- **代码仓库**：https://github.com/lkylkyhyl/lkylkyhyl.git.io
