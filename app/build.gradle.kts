plugins {
    id("com.android.application") version "9.2.0"
    id("org.jetbrains.kotlin.plugin.compose") version "2.3.10"
}
android {
    namespace = "dev.five"
    compileSdk = 37
    buildToolsVersion = "37.0.0"
    defaultConfig {
        applicationId = "dev.five"
        minSdk = 29
        targetSdk = 36
        versionCode = 6
        versionName = "0.6"
    }
    buildFeatures { compose = true }
}
dependencies {
    implementation("androidx.xr.compose:compose:1.0.0-rc02")
    implementation("androidx.xr.scenecore:scenecore:1.0.1")
    implementation("androidx.xr.runtime:runtime:1.0.0")
    implementation("androidx.activity:activity-compose:1.12.4")
    implementation("androidx.compose.foundation:foundation:1.10.5")
}

if (findProject(":moonlight") != null) {
    android.packaging.resources.merges += setOf("META-INF/LICENSE.md", "META-INF/NOTICE.md")
    dependencies { debugImplementation(project(":moonlight")) }
    android.sourceSets["debug"].apply {
        manifest.srcFile("src/moon/AndroidManifest.xml")
    }
}
