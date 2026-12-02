val chiselVersion = "6.5.0"

lazy val commonSettings = Seq(
  organization := "edu.berkeley.cs",
  version := "1.0",
  scalaVersion := "2.13.12",
  parallelExecution in Global := false,
  scalacOptions ++= Seq("-deprecation","-unchecked"),
  // addCompilerPlugin("edu.berkeley.cs" % "chisel3-plugin" % chiselVersion cross CrossVersion.full),
  addCompilerPlugin("org.chipsalliance" % "chisel-plugin" % chiselVersion cross CrossVersion.full),
  // libraryDependencies ++= Seq("edu.berkeley.cs" %% "chisel3" % chiselVersion),
  libraryDependencies ++= Seq("org.chipsalliance" %% "chisel" % chiselVersion),
  libraryDependencies ++= Seq("org.json4s" %% "json4s-jackson" % "4.0.5"))

lazy val vivado = (project in file("."))
  .dependsOn(cde)
  .dependsOn(boom)
  .dependsOn(rocketchip)
  .dependsOn(sifive_cache)
  .dependsOn(gemmini)
  .settings(commonSettings)
  .settings(assemblyJarName in assembly := "system.jar")
  .settings(assemblyMergeStrategy in assembly := {
    case PathList("META-INF", xs @ _*) => MergeStrategy.discard
    case x => MergeStrategy.first
  })

lazy val hardfloat  = (project in file("rocket-chip/dependencies/hardfloat"))
  .settings(commonSettings)

lazy val rocket_macros = (project in file("rocket-chip/macros"))
  .settings(commonSettings)

lazy val diplomacy = (project in file("rocket-chip/dependencies/diplomacy"))
  .dependsOn(cde)
  .settings(commonSettings)
  .settings(scalaSource in Compile := baseDirectory.value / "diplomacy")
  .settings(libraryDependencies ++= Seq("com.lihaoyi" %% "sourcecode" % "0.3.1"))

lazy val rocketchip = (project in file("rocket-chip"))
  .dependsOn(cde)
  .dependsOn(hardfloat)
  .dependsOn(rocket_macros)
  .dependsOn(diplomacy)
  .settings(commonSettings)
  .settings( // Settings for scalafix
    semanticdbEnabled := true,
    semanticdbVersion := scalafixSemanticdb.revision,
    scalacOptions += "-Ywarn-unused"
  )
  .settings(libraryDependencies ++= Seq("com.lihaoyi" %% "mainargs" % "0.5.0"))

lazy val rocketchip_blocks = (project in file("generators/rocket-chip-blocks"))
  .dependsOn(rocketchip)
//  .settings(libraryDependencies ++= rocketLibDeps.value)
  .settings(commonSettings)

lazy val testchipip = (project in file("generators/testchipip"))
  .dependsOn(cde)
  .dependsOn(rocketchip)
  .dependsOn(rocketchip_blocks)
  .settings(commonSettings)
//  .settings(includeFilter in unmanagedSources := { "Util.scala" || "TraceIO.scala"  || "Serdes.scala" })

lazy val boom = Project(id = "boom", base = file("generators/riscv-boom") / "src")
  .dependsOn(cde)
  .dependsOn(rocketchip)
  .dependsOn(testchipip)
  .settings(commonSettings)
  .settings(scalaSource in Compile := baseDirectory.value / "main/scala")

lazy val sifive_cache = (project in file("generators/sifive-cache"))
  .dependsOn(cde)
  .dependsOn(rocketchip)
  .settings(commonSettings)
  .settings(scalaSource in Compile := baseDirectory.value / "design/craft")

lazy val gemmini = (project in file("generators/gemmini"))
  .dependsOn(cde)
  .dependsOn(rocketchip)
  .dependsOn(testchipip)
  .dependsOn(targetutils)
  .settings(commonSettings)
  // Use the same Chisel and Rocket Chip as the rest of the SoC.
  .settings(libraryDependencies ~= (_.filterNot(dep =>
    dep.organization == "edu.berkeley.cs" && Set("chisel3", "rocketchip").contains(dep.name))))

lazy val targetutils = (project in file("generators/targetutils"))
  .settings(commonSettings)

lazy val cde = (project in file("rocket-chip/dependencies/cde"))
  .settings(commonSettings)
  .settings(scalaSource in Compile := baseDirectory.value / "cde/src/chipsalliance/rocketchip")
