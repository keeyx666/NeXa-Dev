# Preserve readable source locations for release crash diagnostics.
# JSON and SQLite fields are explicit strings, not reflection over Java fields.
# Android entry points are kept by the Android Gradle plugin's generated rules.
-keepattributes SourceFile,LineNumberTable

# Keep the owner client's activity graph and vault callbacks stable under R8.
# The release gate still verifies non-debuggable flags, signing and runtime behavior;
# resource shrinking remains enabled. This avoids platform-dependent reflective/native
# stripping while the supported API range is 26-35.
-keep class com.nexa.dev.** { *; }
-keep class net.zetetic.database.** { *; }
-keep class androidx.sqlite.** { *; }
