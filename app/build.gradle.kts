import java.util.Base64

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "com.anixart.studio"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.anixart.studio"
        minSdk = 24
        targetSdk = 35
        versionCode = 5
        versionName = "1.4"

        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }

    // Stable debug signing key: subsequent CI APKs can update this installation in place.
    val stableKeystore = rootProject.file("signing/anixart-studio-debug.jks")
    val encodedKeystore = rootProject.file("signing/anixart-studio-debug.jks.b64")
    if (!stableKeystore.exists()) {
        stableKeystore.parentFile.mkdirs()
        stableKeystore.writeBytes(Base64.getDecoder().decode(encodedKeystore.readText().trim()))
    }
    signingConfigs {
        create("stableDebug") {
            storeFile = stableKeystore
            storePassword = "studio-update-2027"
            keyAlias = "anixartstudio"
            keyPassword = "studio-update-2027"
        }
    }
    buildTypes {
        getByName("debug") {
            signingConfig = signingConfigs.getByName("stableDebug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

chaquopy {
    defaultConfig {
        version = "3.11"
        pip {
            install("requests==2.32.3")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.work:work-runtime-ktx:2.10.0")
}
