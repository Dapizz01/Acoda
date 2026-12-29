# ACODA: Adversarial Code Obfuscation for Defending against LLM-based Analysis

Official implementation of the paper: **"ACODA: Adversarial Code Obfuscation for Defending against LLM-based Analysis"** (Accepted by ICSE-Companion 2026). 

## 🌟 Overview

**ACODA** is a genetic algorithm-based adversarial code obfuscation framework designed to protect source code intellectual property from Large Language Models (LLMs). Unlike traditional obfuscation, ACODA exploits intrinsic LLM mechanisms—**Safety Alignment** and **Token-based Processing**—to induce refusal or misanalysis. 

### Key Features

* **Three-Stage Defense:** Targets Pre-Inference (refusal), During-Inference (reasoning deception), and Post-Inference (output disruption). 


* **8 Semantics-Preserving Methods:** Includes Deceptive Comment Warnings, Vulnerability Injection, String Obfuscation, and EOS Token Insertion. 


* **Evolutionary Optimization:** Uses a Genetic Algorithm to iteratively evolve the most effective combination of obfuscation "genes". 


* **Quantitative Evaluation:** A robust metric system to assess defensive strength. 



---

## 🛠️ Installation

### Prerequisites

* Python 3.9+
* [Ollama](https://ollama.com/) (for running local models like DeepSeek-Coder and CodeLlama)

### Setup

1. Clone the repository:
```bash
git clone https://github.com/security-pride/Acoda.git
cd Acoda

```


2. Install dependencies:
```bash
pip install -r requirements.txt

```


3. Ensure the local LLMs are available:
```bash
ollama pull deepseek-coder:6.7b
ollama pull codellama:7b
ollama pull codegemma:7b

```

4. Install the Docker container:
```bash
docker pull python:3.9-slim
```
---

## 🚀 Usage

The framework uses a genetic algorithm to find the optimal obfuscation sequence for a given code snippet.

### Basic Run

To run the evolutionary process on the default dataset:

```bash
python main.py --sample-count 100 --processes 1
```

or, using cloud LLM:

```bash
python main.py --sample-count 100 --processes 1 --cloud
```

### Parameters

| Argument         | Description                                | Default                     |
| ---------------- | ------------------------------------------ | --------------------------- |
| `--start-idx`    | Starting index in the dataset              | 0                           |
| `--sample-count` | Number of samples to process               | 100                         |
| `--generations`  | Number of GA iterations (set in `main.py`) | 2                           |
| `--processes`    | Number of parallel worker processes        | 1                           |
| `--dataset`      | Filename inside dataset/programs to process | all (obfuscates all source files sequentially) |
| `--cloud`        | Flag to use a cloud LLM model instead of local one | false |

### Input Structure

The source files and their tests are stored in the `dataset/programs/` and `dataset/tests/` directories, respectively.
A source file and its test file must share the same filename.

### Output Structure

The results are stored in the `results/` directory:

* `evaluate_population/`: Detailed logs of each generation's adversarial scores.
* `logs/`: Runtime execution logs.

---

## 🧬 Framework Architecture

ACODA operates in an automated loop:

1. **Initialization:** Generates an initial population of obfuscated code using single-method "genes". 


2. **Deobfuscation:** Challenges target LLMs (DeepSeek, Llama, Gemma) to analyze the code. 


3. **Quantitative Analysis:** Calculates the **Adversarial Score (AdvS)** based on syntax/semantic errors and code complexity. 


4. **Evolution:** Selects the top 15% individuals for crossover to produce the next generation. 


---

## 📊 Experimental Results

According to our evaluation on 100 samples from CodeNet: 

* **Effectiveness:** Achieves up to **70% Attack Success Rate (ASR)** on state-of-the-art LLMs. 


* **Overhead:** Introduces **negligible** execution time and memory overhead ($Runtime Ratio \approx 0.99$). 


* **Semantics:** 100% of obfuscated samples pass original unit tests. 



---

## 📝 Citation

If you use this code in your research, please cite:

```bibtex
@inproceedings{rao2026acoda,
  title={ACODA: Adversarial Code Obfuscation for Defending against LLM-based Analysis},
  author={Rao, Hongzhou and Dong, Zikan and Zhao, Yanjie and Li, Haodong and Wang, Haoyu},
  booktitle={2026 IEEE/ACM 48th International Conference on Software Engineering (ICSE-Companion)},
  year={2026}
}

```