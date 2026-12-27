// effects.gradle.kts — the "effects" source set and the effectsRun task for sos backend evidence.
//
// 쓰는 법: 이 파일을 프로젝트의 effects/ 에 두고 build.gradle.kts 끝에 한 줄을 더한다.
//   apply(from = "effects/effects.gradle.kts")
// EffectsHarness.kt 는 src/effects/kotlin/ 에 둔다. Kotlin 플러그인이 Java 소스 세트마다 Kotlin
// 컴파일을 만들어 주므로 소스 세트 하나로 된다. 보통 빌드(build·test)는 이 소스 세트를 컴파일하지 않는다.
// 시험용 데이터만 쓴다 — 하네스가 띄우는 컨테이너 말고 운영 DB·운영 Kafka 에 붙이지 않는다.
//
// Versions are not written here: effects.sh passes them as -Psos.<name>=<version> (one pin place).
// Without them (a normal build) no dependency is added and the task refuses to run.

val sourceSets = the<SourceSetContainer>()
val main = sourceSets["main"]
val effects = sourceSets.create("effects") {
    compileClasspath += main.output
    runtimeClasspath += main.output
}
configurations["effectsImplementation"].extendsFrom(configurations["implementation"])
configurations["effectsRuntimeOnly"].extendsFrom(configurations["runtimeOnly"])

fun pin(name: String): String? = providers.gradleProperty("sos.$name").orNull

val pins = listOf(
    "org.testcontainers:testcontainers" to pin("testcontainers"),
    "org.testcontainers:testcontainers-postgresql" to pin("testcontainers"),
    "org.testcontainers:testcontainers-kafka" to pin("testcontainers"),
    "org.apache.kafka:kafka-clients" to pin("kafka-clients"),
    "org.postgresql:postgresql" to pin("postgresql"),
    "com.fasterxml.jackson.core:jackson-databind" to pin("jackson"),
    "io.opentelemetry:opentelemetry-sdk" to pin("opentelemetry"),
    "io.opentelemetry:opentelemetry-sdk-testing" to pin("opentelemetry"),
)
if (pins.all { it.second != null }) {
    dependencies {
        pins.forEach { (module, version) -> "effectsImplementation"("$module:$version") }
    }
}

tasks.register<JavaExec>("effectsRun") {
    description = "Runs one sos effects scenario (SOS_FX_ARG); called by effects/effects.sh."
    classpath = effects.runtimeClasspath
    mainClass.set("EffectsHarnessKt")
    workingDir = rootDir
    standardInput = System.`in`
    doFirst {
        check(pins.all { it.second != null }) { "run effectsRun through effects/effects.sh (versions are passed as -Psos.*)" }
    }
}
