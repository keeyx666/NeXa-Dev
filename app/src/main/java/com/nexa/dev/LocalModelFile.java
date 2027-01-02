package com.nexa.dev;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.function.IntConsumer;

/** Copy in bounded chunks into private no-backup storage, then publish atomically. */
final class LocalModelFile {
    static final String NAME = "Qwen3-0.6B-Q8_0.gguf";
    static final String ASSET_NAME = "models/Qwen3-0.6B-Q8_0.gguf";
    static final long SIZE = 639446688L;
    static final String HASH = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031";
    interface Source { InputStream open() throws IOException; }

    static File prepare(File dir, Source bundled, IntConsumer progress) throws IOException {
        return install(new File(dir, NAME), bundled, progress, SIZE, HASH);
    }

    static File install(File target, Source bundled, IntConsumer progress, long size, String hash) throws IOException {
        if (Files.isRegularFile(target.toPath(), LinkOption.NOFOLLOW_LINKS) && target.length() == size) {
            try (InputStream existing = Files.newInputStream(target.toPath(), LinkOption.NOFOLLOW_LINKS)) {
                if (verify(existing, null, size, hash, progress)) return target;
            }
        }
        File part = new File(target.getParentFile(), target.getName() + ".part");
        Files.deleteIfExists(part.toPath());
        // Do not reclaim other applications' caches. A short write or fsync failure
        // aborts publication and leaves the last complete model in place.
        try {
            try (InputStream input = bundled.open(); FileOutputStream output = new FileOutputStream(part)) {
                if (!verify(input, output, size, hash, progress)) throw new IOException("Model checksum mismatch");
                output.getFD().sync();
            }
            Files.move(part.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            return target;
        } finally { Files.deleteIfExists(part.toPath()); }
    }

    private static boolean verify(InputStream in, FileOutputStream out, long size, String hash, IntConsumer progress) throws IOException {
        MessageDigest md;
        try { md = MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException impossible) { throw new IOException(impossible); }
        byte[] block = new byte[256 * 1024];
        long bytes = 0;
        int last = -1;
        for (int n; (n = in.read(block)) != -1;) {
            if (Thread.currentThread().isInterrupted()) throw new java.io.InterruptedIOException();
            if ((bytes += n) > size) return false;
            md.update(block, 0, n);
            if (out != null) out.write(block, 0, n);
            int percent = (int) (bytes * 100 / size);
            if (percent != last) progress.accept(last = percent);
        }
        StringBuilder actual = new StringBuilder(64);
        for (byte b : md.digest()) actual.append(Character.forDigit((b & 255) >> 4, 16)).append(Character.forDigit(b & 15, 16));
        return bytes == size && hash.contentEquals(actual);
    }
}
