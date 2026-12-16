> ⚠️ الملف ده بيوصف تصميم نسخة P-Zone القديمة. هيتحدّث لراصد في المرحلة R6.

# Design System Specification: The Submerged Intelligence

## 1. Overview & Creative North Star
**The Creative North Star: "The Submerged Intelligence"**
This design system moves away from the "flat-web" aesthetic and toward a sophisticated, high-tech environment that feels like a precision instrument submerged in deep water. It is designed for high-density data management where efficiency is paramount, but the experience must feel premium and authoritative.

We break the "template" look by utilizing **Tonal Layering** and **Intentional Asymmetry**. Rather than a rigid grid of boxes, we use expansive breathing room (Spacing Scale 16 and 20) to separate logical clusters, while using glassmorphic overlays to suggest depth and hierarchy. The visual signature is defined by the contrast between the dark, atmospheric depths of the teal-charcoal backgrounds and the sharp, cream-colored editorial typography.

---

## 2. Colors & Surface Philosophy
The palette is built on a foundation of deep teals and charcoals to reduce eye strain during long-form data analysis, punctuated by high-contrast accents.

### The "No-Line" Rule
**Explicit Instruction:** Designers are prohibited from using 1px solid borders to define sections. Layout boundaries must be established solely through:
1.  **Background Shifts:** Placing a `surface_container_low` (#0a1f1e) module against the `surface` (#031716) background.
2.  **Tonal Transitions:** Using subtle variations in teal saturation to guide the eye.

### Surface Hierarchy & Nesting
Treat the UI as a series of physical layers. Each layer represents a step closer to the user:
*   **Base Level:** `surface` (#031716) – The deep foundation.
*   **Mid-Level Modules:** `surface_container` (#0e2322) – For primary content blocks.
*   **Active/Elevated Modules:** `surface_container_highest` (#243837) – Reserved for active states or focused data views.

### The "Glass & Gradient" Rule
Floating elements (modals, dropdowns, hovered stat cards) must utilize **Glassmorphism**.
*   **Formula:** `surface_container_high` (#192d2c) at 60% opacity + `backdrop-filter: blur(12px)`.
*   **Signature Textures:** Apply a subtle linear gradient to main CTAs (Primary #77d5db to Primary-Container #0e8389) at a 135-degree angle to add a "liquid-crystal" finish.

---

## 3. Typography
We utilize a dual-font strategy to balance high-tech precision with editorial authority.

*   **Display & Headlines (Manrope):** Chosen for its geometric clarity. Use `display-lg` and `headline-md` to anchor page sections. These should be set in `on_surface` (#d0e7e5) to maintain a soft but clear presence.
*   **Body & Labels (Inter/Segoe UI):** Used for all functional data. While the original request suggested Segoe UI, we utilize **Inter** for its superior tabular lining (essential for data management).
*   **Scale Application:**
    *   **Data Values:** Use `title-lg` for primary metrics.
    *   **Captions:** Use `label-sm` in `tertiary` (#d2c5ab) to provide an "annotated" feel, similar to a technical blueprint.

---

## 4. Elevation & Depth
Depth is not an effect; it is a functional tool for information architecture.

*   **The Layering Principle:** Avoid shadows for static elements. Achieve "lift" by stacking: a `surface_container_lowest` card sitting atop a `surface_container_low` section creates a natural indentation.
*   **Ambient Shadows:** For floating glass components, use a shadow that mimics the environment:
    *   `box-shadow: 0 20px 40px rgba(0, 17, 16, 0.5);` (A tinted shadow using `surface_container_lowest`).
*   **The "Ghost Border" Fallback:** If a separator is required for accessibility, use the `outline_variant` token (#3e4949) at **15% opacity**. This creates a "glint" on the edge rather than a hard line.

---

## 5. Components

### Glassmorphic Stat Cards
*   **Structure:** No solid background. Use a 60% opaque `surface_container_high` with 12px blur.
*   **The Accent Edge:** Apply a 2px left-side border using the status colors (Green, Blue, Red, Yellow) to categorize the data at a glance.
*   **Corner Radius:** `xl` (0.75rem).

### Sidebar Navigation
*   **Background:** `surface_container_lowest` (#001110).
*   **State:** Active items should not use a background box. Use a `primary` (#77d5db) vertical "light bar" (2px wide) on the far left and transition the icon color to `primary_fixed`.

### Action Buttons
*   **Primary:** Gradient fill (Primary to Primary-Container). `md` (0.375rem) roundedness.
*   **Secondary:** Ghost style. No fill, `tertiary` (#d2c5ab) text, with a Ghost Border (15% opacity).
*   **Sizing:** Padding `2.5` (vertical) by `5` (horizontal) for a wide, cinematic feel.

### Data Preview Console
*   **Background:** `surface_container_lowest`. 
*   **Styling:** Monospaced data fonts. Forbid dividers between entries; use `spacing-4` (0.9rem) to create clear vertical groupings.
*   **Inner Glow:** A subtle `inset` shadow (2px blur) using `surface_container_highest` to make the console feel recessed into the dashboard.

### Dropdown Menus
*   **Material:** Full Glassmorphism.
*   **Interaction:** Items shift to `surface_bright` (#293d3c) on hover. Forbid 100% white text; use `on_surface_variant` (#bdc9c9) for secondary menu info.

---

## 6. Do's and Don'ts

### Do:
*   **Do** use `tertiary` (#d2c5ab) for secondary labels and metadata to create an "archival" feel.
*   **Do** lean into asymmetry. If a dashboard has three cards, consider making the primary metric wider (e.g., 2/3 width) than the others.
*   **Do** use `spacing-20` (4.5rem) between major functional groups to prevent "data fatigue."

### Don't:
*   **Don't** use 100% white (#FFFFFF). All "white" text should be `on_surface` (#d0e7e5) to maintain the submerged, low-light aesthetic.
*   **Don't** use standard 1px dividers. If content needs separation, use a `surface_container_low` strip or simply empty space.
*   **Don't** use high-intensity shadows. Shadows should feel like ambient light blockage, not a floating sticker effect.