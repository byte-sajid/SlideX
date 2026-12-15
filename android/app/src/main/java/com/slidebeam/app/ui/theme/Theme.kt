package com.slidebeam.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Pure-black palette with a single high-contrast accent. */
object Sb {
    val Background = Color(0xFF000000)
    val Surface = Color(0xFF0C0C0C)
    val SurfaceRaised = Color(0xFF171717)
    val Border = Color(0xFF262626)
    val Accent = Color(0xFFFF2A2A)
    val AccentMuted = Color(0xFF3A0B0B)
    val Text = Color(0xFFF4F4F4)
    val Muted = Color(0xFF8D8D8D)
    val Green = Color(0xFF34D27B)
    val Amber = Color(0xFFFFB020)
}

private val Colors = darkColorScheme(
    primary = Sb.Accent,
    onPrimary = Color.White,
    primaryContainer = Sb.AccentMuted,
    onPrimaryContainer = Color(0xFFFFD9D9),
    secondary = Color(0xFFE6E6E6),
    onSecondary = Color.Black,
    background = Sb.Background,
    onBackground = Sb.Text,
    surface = Sb.Surface,
    onSurface = Sb.Text,
    surfaceVariant = Sb.SurfaceRaised,
    onSurfaceVariant = Sb.Muted,
    outline = Sb.Border,
    outlineVariant = Sb.Border,
    error = Color(0xFFFF5252),
    onError = Color.Black,
)

private val Typography = Typography(
    displaySmall = TextStyle(fontSize = 32.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp),
    headlineMedium = TextStyle(fontSize = 26.sp, fontWeight = FontWeight.Bold),
    titleLarge = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.SemiBold),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold),
    bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 22.sp),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp),
    labelLarge = TextStyle(fontSize = 15.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.4.sp),
)

@Composable
fun SlideBeamTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = Colors, typography = Typography, content = content)
}
