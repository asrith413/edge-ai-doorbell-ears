# 06. Mission 5: Laptop vs Board (Domain Shift & Classifier)

## 1. Domain Shift: What It Is and Why It Matters

When edge models are trained on high-performance laptops using 32-bit or 64-bit floating-point audio pipelines, deploying them onto microcontroller hardware can lead to **domain shift** — a degradation in classification accuracy caused by discrepancies between training features and inference features:
1. **Mathematical Divergence**: Differences between GCC/Clang on 32-bit Xtensa architecture and NumPy/FFTW on x86-64.
2. **Quantisation Noise**: Replacing continuous float32 values with 16-bit or 8-bit integers.
3. **Aliasing Distortion**: Omitting anti-aliasing filters on downsampled audio.

---

## 2. Isolating the Causes of Domain Shift

To determine the exact source of discrepancy, we evaluate the error at two distinct stages:

```
[ Original float32 Audio ]
            |
            | (Difference A: Quantisation Noise)
            v
[ Dequantised Samples (xhat) ]  ======(NumPy)======>  [ NumPy Features on xhat ]
            |                                                     |
            | (Link Transmission)                                | (Difference B: Board C++ Maths)
            v                                                     v
[ Board Dequantised Audio ]     ======(ESP32-S3)===>  [ Board Features ]
```

### A. Cause 1: Board C++ Math Accuracy (Difference B)
We run NumPy's feature extractor on the **exact same quantised integer samples** transmitted to the board:
- **Mean Absolute Difference**: **0.00002 dB**
- **Worst Absolute Difference**: **0.000134 dB** over the full retained int16 dataset

The ESP32-S3 FFT and log-mel pipeline stays within the 0.05 dB same-input tolerance.

### B. Cause 2: Quantisation Noise (Difference A)
We compare original float32 laptop features against the board's features:
- In speech classes (`on`, `off`, `stop`, `go`): Mean error is **0.00 dB**; speech harmonics align with the laptop within $\pm 0.02$ dB.
- In quiet silence frames (`_silence`): The worst-case difference is **0.15 dB** in upper frequency bands ($> 5$ kHz). This occurs because 16-bit quantization noise sets a slight floor above the floating-point zero.

---

## 3. Comparison Across 4 Stream Configurations

We benchmark four configurations across the 144 clips. In the 8 kHz experiment, the laptop reference uses filtered audio and the board capture uses unfiltered audio. Matching the exact unfiltered board input in NumPy isolates the much smaller computation error.

| Configuration ID | Settings Description | Laptop vs Board Mean Error | Laptop vs Board Worst Error | Dominant Error Cause |
|---|---|---|---|---|
| `i16_16k_S1` | 16 kHz, int16, S=1.0, filter on | 0.0047 dB | 0.15 dB | 16-bit quantisation noise. |
| `i8_16k_S1` | 16 kHz, int8, S=1.0, filter on | 1.48 dB | 19.13 dB | 8-bit quantisation noise in quiet bands. |
| `i8_16k_S05` | 16 kHz, int8, S=0.5, filter on | 0.77 dB | 28.43 dB | Finer resolution on average, with occasional clipped peaks. |
| `i16_8k_nofilter` | 8 kHz, int16, S=1.0, board filter off | 7.77 dB | 48.24 dB | Aliasing dominates. Same-input computation error is below 0.0001 dB. |

---

## 4. Downstream Impact: Nearest-Centroid Classifier

To prove whether these feature discrepancies affect actual machine learning accuracy, we evaluate a **Nearest-Centroid Classifier**.

### Classifier Architecture & Protocol:
1. **Feature Vector**: For each 1-second clip, compute the mean $\mu_m$ and standard deviation $\sigma_m$ across time for all 40 mel bands:
   $$\mathbf{x}_{\text{clip}} = [\mu_1, \dots, \mu_{40}, \sigma_1, \dots, \sigma_{40}] \in \mathbb{R}^{80}$$
2. **Dataset Partition**:
   - $2/3$ Training set (96 clips)
   - $1/3$ Test set (48 clips)
   - Random seed fixed at $0$ for reproducibility.
3. **Standardisation**: Compute global mean and standard deviation from the training set and normalize both training and test vectors:
   $$\mathbf{z} = \frac{\mathbf{x} - \boldsymbol{\mu}_{\text{train}}}{\boldsymbol{\sigma}_{\text{train}} + 10^{-6}}$$
4. **Centroid Computation**: Compute the mean vector for each of the 6 classes on the normalized training set:
   $$\mathbf{c}_k = \frac{1}{|C_k|} \sum_{i \in C_k} \mathbf{z}_i, \quad k \in \{\text{on, off, stop, go, unknown, silence}\}$$
5. **Inference**: Assign each test vector to the nearest centroid using Euclidean distance:
   $$\hat{y} = \arg\min_k \|\mathbf{z}_{\text{test}} - \mathbf{c}_k\|_2^2$$

### Accuracy Results: Train on Laptop $\to$ Test on Laptop vs Board

| Configuration | Test on Laptop Features | Test on Board Features | Impact of Domain Shift |
|---|---|---|---|
| **`i16_16k_S1` (Proposed)** | **75.00%** | **75.00%** | **0.00% change!** Perfect domain transfer. |
| **`i8_16k_S1`** | 75.00% | **62.50%** | **-12.50% drop!** Hiss causes misclassification. |
| **`i8_16k_S05`** | 75.00% | **72.92%** | **-2.08% drop.** Moderate degradation. |
| **`i16_8k_nofilter`** | 56.25% | **10.42%** | 45.83 percentage-point drop with unfiltered board audio. |

---

## 5. Final Engineering Defense: The Shipping Setting

We recommend shipping **16 kHz, int16, Scale $S = 1.0$, Anti-alias Filter ON**:
1. **Zero Downstream Accuracy Loss**: Accuracy matches laptop training features at **75.00%** with zero domain shift penalty.
2. **Link Margin**: Generates 32 kB/s of raw audio. Over a 2 Mbaud UART bridge (186 kB/s usable), this provides a **$5.8\times$ throughput margin**.
3. **Compute Headroom**: Feature extraction uses about **1.62 ms of each 20 ms hop**, or 8.1% of that frame budget.
4. **Storage Feasibility**: The 4.608 MB recording fits comfortably within the 8 MB OPI PSRAM and survives in the 7.2 MB LittleFS flash partition with over 2.5 MB of spare capacity.
