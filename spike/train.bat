@echo off
title Kestrel spike - train small brain (Qwen3.5-0.8B LoRA)
echo Training ~600 teacher examples on CPU (about 1 hour). Pauses itself if free RAM drops below 2.5 GB.
echo Close browsers first. Results: E:\dev\kestrel\spike\logs\train-v1.log
cd /d E:\dev\kestrel\spike\bench
E:\dev\kestrel\spike\trainvenv\Scripts\python.exe train_lora.py train E:\dev\kestrel\spike\train\batch1.jsonl E:\dev\kestrel\spike\train\lora-v1 70 600 8 > ..\logs\train-v1.log 2>&1
echo Training done. Running exams (base vs trained)...
E:\dev\kestrel\spike\trainvenv\Scripts\python.exe train_lora.py exam none base-08b-short >> ..\logs\train-v1.log 2>&1
E:\dev\kestrel\spike\trainvenv\Scripts\python.exe train_lora.py exam E:\dev\kestrel\spike\train\lora-v1 lora-v1-08b >> ..\logs\train-v1.log 2>&1
findstr /C:"== " ..\logs\train-v1.log
echo Done. Tell Claude: "training finished, read train-v1.log".
pause
