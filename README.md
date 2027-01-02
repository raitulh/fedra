# Fedra X4

**Dual-core INT8 inference accelerator in SystemVerilog** with a Python model compiler, Verilator regressions, UART host driver, offline digit lab and an experimental ECP5 bitstream.

[Open the offline lab file](Raitul-X4-Lab.html) · [Download the project](https://github.com/raitulh/fedra/archive/refs/heads/main.zip) · [Architecture](docs/architecture.md) · [Tests](docs/verification.md) · [Board notes](fpga/README.md)

[![Fedra X4 concept render](docs/assets/fedra-x4.webp)](Raitul-X4-Lab.html)

*Concept render of the accelerator. The lab uses saved Verilator results and a local model for drawings.*

## দুই কোরের ইনফারেন্স অ্যাক্সেলারেটর

একই মডেলের ওজন ব্যবহার করে দুই কোর একসঙ্গে দুটি আলাদা ছবি শনাক্ত করে। প্রতি কোরে ৮টি INT8 multiply–accumulate লেন আছে। একটি ছবির ব্যাচে দ্বিতীয় কোরের কাজ থাকে না।

এই সংস্করণে RTL, ছোট মডেলের কম্পাইলার, UART হোস্ট কোড, উদাহরণ মডেল ও পরীক্ষার ফল আছে। এটি FPGA গবেষণার প্রোটোটাইপ। NVIDIA GPU-এর সমান ক্ষমতা, CUDA সামঞ্জস্য বা তৈরি চিপের পারফরম্যান্স প্রমাণ করা হয়নি।

### এক মিনিটে চেষ্টা করো

১. ZIP খুলে `Raitul-X4-Lab.html` ব্রাউজারে খোলো। ইন্টারনেট লাগে না। **Explore architecture** থেকে দুই কোর কীভাবে কাজ করে দেখো। তারপর **Benchmarks**-এ গিয়ে **Images** থেকে প্রথমে ১ এবং পরে ৩৬০ বেছে নিয়ে সাইকেল তুলনা করো।

২. **Open digit lab** থেকে **Next error** চাপলে মডেলের ভুলগুলো দেখতে পাবে। **Clear grid** দিয়ে নিজে একটি অঙ্ক আঁকো। নিজের আঁকা অঙ্কের ফল JavaScript মডেল দিয়ে গণনা হয়। **Restore sample** চাপলে RTL সিমুলেশনের সংরক্ষিত ফল ফিরে আসবে।

৩. Python 3.10 বা নতুন সংস্করণ থাকলে এই ফোল্ডারে টার্মিনাল খুলে চালাও। Windows-এ প্রয়োজনে `python`-এর জায়গায় `py` লেখো। অতিরিক্ত প্যাকেজ বা GPU দরকার নেই।

```shell
python quickcheck.py
python demo.py
python demo.py --count 3 --format fp16 --export input.bin
```

প্রথম কমান্ড ফাইলের অখণ্ডতা, ট্রেন ও টেস্ট ডেটা আলাদা থাকা, ৩৬০টি সংরক্ষিত ফল এবং ৮০টি বেঞ্চমার্কের সাইকেল যাচাই করে। দ্বিতীয়টি Python-এ মডেল চালায়। তৃতীয়টি কন্ট্রোলারের জন্য একটি বাইনারি মেমরি ইমেজ তৈরি করে। নতুন RTL সিমুলেশনের জন্য নিচের নির্দেশনা দেখো।

### কী মাপা হয়েছে

একই X4 সার্কিটের এক ও দুই কোর মোডে Verilator-এর ফল। নিচের পূর্ণ ব্যাচে মূল কন্ট্রোলারের বাইরের মেমরি মডেল ব্যবহার করা হয়েছে। FPGA রেফারেন্স বোর্ডে ইনপুট ভাগ করে পাঠাতে হয়। UART দিয়ে পাঠানোর সময় এই টেবিলে নেই।

| ইনপুট ও মেমরি | ছবি | ১ কোরে সাইকেল | ২ কোরে সাইকেল |
|---|---:|---:|---:|
| INT8, নতুন মডেল | 1 | 808 | 808 |
| INT8, নতুন মডেল | 2 | 1,207 | 829 |
| INT8, নতুন মডেল | 360 | 144,049 | 76,009 |
| INT8, আগে লোড করা মডেল | 360 | 143,640 | 75,600 |
| INT8, মেমরিতে দেরি, seed 729 | 360 | 149,347 | 81,326 |
| FP16 বা BF16 ইনপুট, নতুন মডেল | 360 | 146,929 | 78,889 |

৩৬০টি ছবির প্রথম INT8 পরীক্ষায় দুই কোরে ৪৭.২৩% কম সাইকেল লাগে। একই ক্লক ধরে সাইকেলের অনুপাত ১.৮৯৫ গুণ। দুই মোডেই ৩৫৩টি সঠিক, অর্থাৎ ৯৮.০৬%। এটি নির্দিষ্ট handwritten digits টেস্ট সেটের ফল। ৩৬০টি ছবির প্রতিটির ৩২টি hidden activation ও ১০টি logit Python হিসাবের সঙ্গে মিলে গেছে।

### দুটো আলাদা গণনার পথ

- **প্রধান মডেল** ৬৪টি ফিচার নেয়। FP16/BF16 ইনপুটকে প্রথমে INT8-এ রূপান্তর করে। এরপর INT8 গুণ ও INT32 যোগ করে। পরীক্ষার ছবির ফিচার পূর্ণসংখ্যা হওয়ায় তিন ফরম্যাটেই একই ফল পাওয়া যায়।
- **স্বতন্ত্র x4_dot** FP16/BF16 মান সরাসরি গুণ করে, সঠিক যোগফল জমায় এবং শেষে একবার FP32-তে রাউন্ড করে। এটি পৃথক RTL মডিউল। বর্তমান বোর্ড বিটস্ট্রিম ও ডিজিট বেঞ্চমার্কে এই ইউনিট সংযুক্ত নেই।

### FPGA এবং X3 সম্পর্কে

রেফারেন্স হিসেবে ULX3S v2.0–v2.1, ECP5 85F, CABGA381, speed grade 6 বেছে নেওয়া হয়েছে। রাউটিংয়ের পর অভ্যন্তরীণ ক্লকের আনুমানিক সর্বোচ্চ গতি ৩২.৮১ MHz। ২৫ MHz রেফারেন্স ক্লক হিসেবে যথেষ্ট মার্জিন আছে। ১০০ MHz পরীক্ষার লক্ষ্য পূরণ হয়নি। বাস্তব বোর্ডে চালানো হয়নি। বোর্ডের রিভিশন, FPGA, পাওয়ার, পিন ও রিসেট যাচাই ছাড়া বিটস্ট্রিম ব্যবহার কোরো না।

মূল X3 ZIP এই সংস্করণ তৈরির সময় পাওয়া যায়নি। সংরক্ষিত Tiny NPU v5-এর reset synchronizer ও MAC ধারণা ব্যবহার করে নতুন কন্ট্রোলার এবং কোর বানানো হয়েছে। আগের ট্রেনিং পদ্ধতি দিয়ে উদাহরণ মডেল আবার তৈরি করা হয়েছে। X3-এর CPU, Transformer বা CUDA পরীক্ষার ফাইল এখানে অন্তর্ভুক্ত নেই। পুরোনো কপি পেলে নিচের কমান্ড দিয়ে মডেল আর প্রতি ছবির ফল মিলিয়ে দেখা যাবে। কমান্ডটি আর্কাইভের কোড চালায় না।

```shell
python tools/check_x3.py Raitul-X3.zip
```

### Rebuild record

The original temporary X4 archive was unavailable during publication. The sources were reconstructed from the project record. The [FPGA rebuild](https://github.com/raitulh/fedra/actions/runs/52301794932) and [RTL simulations](https://github.com/raitulh/fedra/actions/runs/52302673198) regenerated the model, test set, bitstream and logs. The checksums apply to this reconstruction. The original ZIP has not been compared byte for byte.

- [Build, tests and benchmark methods](docs/verification.md)
- [RTL ports, arithmetic and binary memory layout](docs/architecture.md)
- [Board assumptions and UART protocol](fpga/README.md)
- [Simulation counters](results/bench.csv) এবং [প্রতি ছবির ফল](results/predictions.csv)

ডেটার উৎস E. Alpaydin ও C. Kaynak (1998), [Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)। scikit-learn-এর digits ডেটা ভাগ করে এই উদাহরণের জন্য JSON-এ রূপান্তর করা হয়েছে। মডেল, লজিট ও শ্রেণির পূর্বাভাস এই প্রকল্পে তৈরি।
