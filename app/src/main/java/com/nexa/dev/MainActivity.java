package com.nexa.dev;

import android.app.Activity;
import android.os.Bundle;

/** Titik masuk aplikasi. NeXaApp mengelola seluruh antarmuka. */
public final class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        // NeXaApp menangani seluruh render; Activity ini hanya host lifecycle.
    }
}
