# Preserve readable source locations for release crash diagnostics.
# JSON and SQLite fields are explicit strings, not reflection over Java fields.
# Android entry points are kept by the Android Gradle plugin's generated rules.
-keepattributes SourceFile,LineNumberTable
