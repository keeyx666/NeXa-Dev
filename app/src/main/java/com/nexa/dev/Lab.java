package com.nexa.dev;

import java.util.Objects;

/** Offline fixtures only. The execution boundary rechecks policy for every call. */
public final class Lab {
    public enum Model { ATLAS, ORBIT }
    public enum Task {
        PERCENT("Harga Rp200.000 turun 20%, lalu naik 20%. Berapa harga akhirnya?",
            "Rp192.000. Setelah diskon harganya Rp160.000. Kenaikan 20% dari Rp160.000 menambah Rp32.000.",
            "Rp200.000. Penurunan dan kenaikan dengan persentase sama saling meniadakan.",
            "Rp192.000. Basis persentase berubah: 200.000 × 0,8 × 1,2 = 192.000."),
        EDIT("Ringkas menjadi maksimal 6 kata: Tim menunda peluncuran karena pengujian belum selesai.",
            "Tim menunda peluncuran karena proses pengujian belum selesai.",
            "Peluncuran ditunda, pengujian belum selesai.",
            "Pertahankan penundaan dan alasannya. Periksa batas enam kata."),
        CODE("Apa hasil pembagian 7 / 2 di Java jika kedua operan bertipe int?",
            "3. Java membuang bagian pecahan pada pembagian bilangan bulat.",
            "3,5 karena hasil pembagian selalu desimal.",
            "3. Untuk memperoleh 3,5 gunakan 7.0 / 2.");
        public final String prompt, atlas, orbit, rubric;
        Task(String prompt, String atlas, String orbit, String rubric) {
            this.prompt = prompt;
            this.atlas = atlas;
            this.orbit = orbit;
            this.rubric = rubric;
        }
    }

    public interface Policy { boolean allowed(Model model); }
    private final Policy policy;
    public Lab(Policy policy) { this.policy = Objects.requireNonNull(policy); }

    public String execute(Model model, Task task) {
        Objects.requireNonNull(model);
        Objects.requireNonNull(task);
        if (!policy.allowed(model)) throw new SecurityException("Model dinonaktifkan di Kontrol.");
        return model == Model.ATLAS ? task.atlas : task.orbit;
    }

    public static final class Comparison {
        public final Model first, second;
        public final String a, b;
        private Comparison(Lab lab, Task task, boolean reverse) {
            first = reverse ? Model.ORBIT : Model.ATLAS;
            second = reverse ? Model.ATLAS : Model.ORBIT;
            a = lab.execute(first, task);
            b = lab.execute(second, task);
        }
    }
    public Comparison compare(Task task, boolean reverse) {
        return new Comparison(this, task, reverse);
    }
}
