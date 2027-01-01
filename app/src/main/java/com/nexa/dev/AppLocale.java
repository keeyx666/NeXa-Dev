package com.nexa.dev;

import android.content.Context;
import android.content.res.Configuration;

import java.util.Locale;

/**
 * NeXa language selection: follow the system locale by default, allow an
 * explicit persistent override, and fall back to Indonesian for any locale
 * without a translation. The override is stored in the shared preferences so
 * it survives process death.
 */
public final class AppLocale {

    public static final String PREFS = "nexa_prefs";
    public static final String KEY_LOCALE = "locale";
    public static final String SYSTEM = "system";
    public static final String LANG_ID = "id";
    public static final String LANG_EN = "en";
    public static final String FALLBACK = LANG_ID;

    private AppLocale() {}

    /** Returns the locale to apply, or null to follow the system setting. */
    public static String resolvePreference(Context context) {
        String stored = context.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getString(KEY_LOCALE, SYSTEM);
        if (stored == null) return SYSTEM;
        String value = stored.trim().toLowerCase(Locale.ROOT);
        if (SYSTEM.equals(value)) return SYSTEM;
        if (value.startsWith(LANG_ID)) return LANG_ID;
        if (value.startsWith(LANG_EN)) return LANG_EN;
        return null; // Unknown choice: follow the system instead of guessing.
    }

    /** Maps a resolved preference to the concrete locale to apply. */
    public static Locale localeFor(String preference) {
        if (LANG_ID.equals(preference)) return Locale.forLanguageTag(LANG_ID);
        if (LANG_EN.equals(preference)) return Locale.forLanguageTag(LANG_EN);
        return Locale.getDefault();
    }

    /** Applies the stored override onto a configuration, in place. */
    public static void applyTo(Context context, Configuration config) {
        Locale locale = localeFor(resolvePreference(context));
        config.setLocale(locale);
        config.setLayoutDirection(locale);
    }

    /** Copies a configuration and applies the stored override to the copy. */
    public static Configuration resolveConfiguration(Context context, Configuration base) {
        Configuration config = new Configuration(base);
        applyTo(context, config);
        return config;
    }

    /** Persists an explicit choice; pass {@link #SYSTEM} to follow the device. */
    public static void save(Context context, String preference) {
        String value = preference == null ? SYSTEM : preference.trim().toLowerCase(Locale.ROOT);
        if (!SYSTEM.equals(value) && !value.startsWith(LANG_ID) && !value.startsWith(LANG_EN)) {
            value = SYSTEM;
        }
        context.getApplicationContext()
                .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .edit().putString(KEY_LOCALE, value).apply();
    }
}