pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
rootProject.name = "Splice XR"
include(":app")
if (providers.gradleProperty("moonHost").isPresent) include(":moonlight")
