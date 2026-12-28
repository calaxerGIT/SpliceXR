plugins {
    id("com.android.library") version "9.2.0"
    id("org.jetbrains.kotlin.plugin.compose") version "2.3.10"
}
val host = providers.gradleProperty("moonHost").get()
require(file("vendor/host").readText() == host && host.matches(Regex("[0-9.]+"))) {
    "Run python moonlight/prepare.py with the same private IPv4 address first"
}
android {
    namespace = "com.limelight"
    compileSdk = 37
    buildToolsVersion = "37.0.0"
    defaultConfig {
        minSdk = 29
        buildConfigField("String", "HOST", "\"$host\"")
    }
    buildFeatures { compose = true; buildConfig = true }
}
dependencies {
    implementation("androidx.xr.compose:compose:1.0.0-rc02")
    implementation("androidx.activity:activity-compose:1.12.4")
    implementation("androidx.compose.foundation:foundation:1.10.5")
    implementation("org.bouncycastle:bcprov-jdk18on:1.85.2")
    implementation("org.bouncycastle:bcpkix-jdk18on:1.85")
    implementation("com.squareup.okhttp3:okhttp:5.5.0")
}
