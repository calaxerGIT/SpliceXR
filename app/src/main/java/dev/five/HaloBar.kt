package dev.five

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsHoveredAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

// Lives below the default panels. Selecting a feed is the same quality hint
// as touching its title. The system still owns moving and resizing panels.
@Composable
internal fun HaloBar(
    expanded: Boolean,
    screens: List<String>,
    onToggle: () -> Unit,
    onSelect: (Int) -> Unit
) {
    Row(
        modifier = Modifier.fillMaxSize().background(Color(0xF0101D25)),
        horizontalArrangement = Arrangement.SpaceEvenly,
        verticalAlignment = Alignment.CenterVertically
    ) {
        if (expanded) {
            screens.forEachIndexed { index, name ->
                HaloAction(name, "Prioritize $name") { onSelect(index) }
            }
        }
        if (expanded) HaloAction("⌄", "Collapse Halo", onToggle)
        else HaloAction("⌃", "Open Halo screen priorities", onToggle)
    }
}

@Composable
private fun HaloAction(label: String, description: String, onClick: () -> Unit) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val focused by source.collectIsFocusedAsState()
    val hovered by source.collectIsHoveredAsState()
    val highlight = focused || hovered || pressed
    val edge = if (highlight) Color(0xFFFFBF79) else Color(0xFF82DBED)
    val shape = RoundedCornerShape(20.dp)
    Box(
        modifier = Modifier
            .size(94.dp, 58.dp)
            .clip(shape)
            .background(if (pressed) Color(0xFF604324) else Color(0xFF172D39))
            .border(1.dp, edge.copy(alpha = if (highlight) 1f else .45f), shape)
            .semantics { contentDescription = description }
            .clickable(
                interactionSource = source,
                indication = null,
                role = Role.Button,
                onClick = onClick
            ),
        contentAlignment = Alignment.Center
    ) {
        BasicText(label, style = TextStyle(color = edge, fontSize = 19.sp))
    }
}
