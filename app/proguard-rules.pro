# Preserve readable source locations for release crash diagnostics.
# JSON and SQLite fields are explicit strings, not reflection over Java fields.
# Android entry points are kept by the Android Gradle plugin's generated rules.
-keepattributes SourceFile,LineNumberTable
# Supaya R8 bisa menyiksa (shrink) offline Qwen/llama offline engine tanpa error annotation CheckerFramework yang hanya dipakai metadata:
-dontwarn org.checkerframework.checker.nonempty.qual.EnsuresNonEmptyIf
-dontwarn org.checkerframework.checker.nullness.qual.EnsuresNonNullIf
-dontwarn org.checkerframework.dataflow.qual.Pure
-dontwarn org.checkerframework.dataflow.qual.SideEffectFree
-dontwarn org.checkerframework.framework.qual.DoesNotUnrefineReceiver
