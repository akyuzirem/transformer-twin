"""İkiz: telemetriyi okur, kendi modelini ona oturtur, ölçülmeyeni belirsizliğiyle kestirir.

İkiz yalnızca telemetriyi (`plants.core.Sample` listesi) görür. Benzeticinin cevap anahtarını
(`Run.truth`, `Run.labels`, `true_params`) asla kullanmaz; onlar yalnızca değerlendirme içindir.
"""
