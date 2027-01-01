import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

// signing/keystore.properties stays out of git. Keep a backup: updates must be signed with the same key.
val signing = Properties().apply {
    rootProject.file("signing/keystore.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}

// A release sets KAVRO_VERSION. 1.2.3 becomes version code 10203, so a newer version always installs over an older one.
val kavroVersion = System.getenv("KAVRO_VERSION")?.takeIf { it.isNotBlank() } ?: "0.4.0"
val kavroCode = kavroVersion.split(".").map { it.toInt() }.let { (a, b, c) -> a * 10000 + b * 100 + c }

android {
    namespace = "app.kavro"
    compileSdk = 36
    defaultConfig {
        applicationId = "app.kavro"
        minSdk = 29
        targetSdk = 35
        versionCode = kavroCode
        versionName = kavroVersion
    }
    signingConfigs {
        if (signing.isNotEmpty()) create("release") {
            storeFile = rootProject.file("signing/" + signing["file"])
            storePassword = signing["password"] as String
            keyAlias = signing["alias"] as String
            keyPassword = signing["password"] as String
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
            signingConfig = signingConfigs.findByName("release")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2025.06.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.core:core-ktx:1.16.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}
