// Claudecopter 65 mm brushed tiny-whoop frame (2026-12-16)
// For Greg's Claudecopter flight controller, BetaFPV 7x16 mm brushed motors, 31 mm props.
// Print flat as modelled (z = 0 on the bed), no supports.
//
//   openscad -o frame.stl  -D 'part="frame"'  frame.scad
//   openscad -o frame_light.stl -D duct_h=8 -D clamp_h=6 -D 'part="frame"' frame.scad
//   openscad -o coupon.stl -D 'part="coupon"' frame.scad
//   part="assembly" shows the board, motors, props and battery as ghosts (preview only)
//
// Axes: front is +Y, right is +X, up is +Z. Motors (QuickSilver/Betaflight order):
//   M1 rear-right, M2 front-right, M3 rear-left, M4 front-left.

part = "frame";            // "frame" | "coupon" | "assembly"

// ---------- Flight controller board (fixed interface) ----------
// Plus-shaped board since 12-17: 29 mm core + four lobes into the duct gaps; outline from the PCB generator.
include <board_outline.scad>
board_w      = 29.0;       // core square edge (lobes in board_outline.scad)
board_t      = 0.8;        // board thickness
top_parts_h  = 3.5;        // tallest top-side part (USB-C)
hole_sq      = 25.5;       // mounting holes on this square, centred
post_h       = 4.0;        // post height from the bed = board underside height (no damper)
post_d       = 3.2;        // post diameter (board allows a post face up to 4 mm)
pilot_d      = 1.2;        // pilot hole for M1.4 self-tapping screws
under_clr    = 2.0;        // board bottom-side parts: keep this clear of plastic under the board
board_clr    = 0.6;        // XY clearance around the board edge where ducts are cut away
plug_from_edge = 7.5;      // motor plug centre (vertical JST 1.25), in from the front/rear edge (6-9 mm)
lead_win     = 6.0;        // duct cut-away outside each plug, so leads rise over the board edge
usb_plug_w   = 12.5;       // USB-C cable overmold width (memory: typical 11-12.5 mm)
usb_plug_h   = 7.0;        // USB-C cable overmold height (memory: typical 6-7 mm)
usb_mid_above_board = 1.6; // USB-C receptacle centre above the board top (memory)
ant_keep_r   = 3.2;        // no plate or duct within this radius of the chip antenna (0 = off). 3.2 since 12-18: the antenna moved 2.6 mm forward and 5.0 would cut through the front-left duct wall (3.45 mm away)

// ---------- Motors and ducts ----------
wheelbase    = 65;                     // motor shaft to motor shaft, diagonal
motor_sq     = wheelbase / sqrt(2);    // 45.96: motor axes on this square
clamp_id     = 6.9;                    // motor clamp bore (tune from the coupon: 6.8 / 6.9 / 7.0)
clamp_wall   = 0.9;                    // clamp tube wall
clamp_h      = 7.0;                    // clamp tube height (motor is 16 mm long; slide it for prop height)
clamp_slot   = 0.8;                    // friction split in the clamp, full height
motor_d      = 7.0;                    // BetaFPV 7x16 can (ghost only)
motor_l      = 16.0;
prop_d       = 31;                     // ghost only
duct_id      = 33;                     // duct inside diameter
duct_wall    = 0.8;                    // duct wall (Arachne prints two 0.4 lines)
duct_h       = 10;                     // duct height from the bed

// ---------- Structure ----------
plate_t      = 0.8;        // centre plate (battery seat)
arm_w        = 2.4;        // post-to-motor arm width
arm_h        = 2.0;        // arm height (must be <= post_h - under_clr)
spoke_w      = 1.6;        // outer spoke, clamp to duct
link_w       = 1.6;        // links between neighbouring ducts
link_h       = 2.0;
lead_ch_w    = 1.4;        // motor lead channel inside width (two ~0.6 mm leads)
lead_wall    = 0.7;
lead_floor   = 0.6;
lead_ch_h    = 2.0;        // must be <= post_h - under_clr where it passes near the board
lead_hole_l  = 3.0;        // gap in the channel floor by the clamp, leads come up through it

// ---------- Battery (1S whoop LiPo, JST-PH 2.0, strapped under the centre plate) ----------
// BetaFPV PH2.0 300mAh 1S 30C page (via search 2026-12-16): 63 x 11 x 6 mm, 8.3 g;
// the older version was 58 x 11 x 6 mm.
batt_l       = 63;
batt_w       = 11;
batt_t       = 6;
strap_w      = 7.0;        // strap / rubber band width (slot length along Y)
strap_t      = 1.8;        // strap thickness (slot width along X)
strap_y      = 8.0;        // the two straps at y = +/- strap_y

// ---------- Coupon ----------
coupon_ids   = [6.8, 6.9, 7.0];
coupon_pitch = 12;

$fn = 64;
eps = 0.01;

duct_ro = duct_id/2 + duct_wall;
clamp_ro = clamp_id/2 + clamp_wall;
hs = hole_sq/2;
bh = board_w/2;
ms = motor_sq/2;

// motor corners [sx, sy] in M1..M4 order
motors = [[1,-1], [1,1], [-1,-1], [-1,1]];

assert(arm_h <= post_h - under_clr + eps, "arms would hit bottom-side parts");
assert(lead_ch_h <= post_h - under_clr + eps, "lead channel would hit bottom-side parts");
assert(plate_t <= post_h - under_clr + eps, "plate would hit bottom-side parts");
assert(link_h <= post_h - under_clr + eps, "links would hit bottom-side parts");

module bar(p1, p2, w, h) {          // flat bar from p1 to p2 on the bed
    hull() { translate(p1) cylinder(d=w, h=h, $fn=24); translate(p2) cylinder(d=w, h=h, $fn=24); }
}

module ring(ri, ro, h) { difference() { cylinder(r=ro, h=h); translate([0,0,-1]) cylinder(r=ri, h=h+2); } }

// Where the frame must not be (posts are added back afterwards)
module keepout() {
    // under and around the board: plastic only below post_h - under_clr
    translate([0, 0, post_h-under_clr]) linear_extrude(50) offset(delta=board_clr) polygon(board_pts);
    // USB-C cable at the rear edge, centre
    usb_z = post_h + board_t + usb_mid_above_board;
    translate([-usb_plug_w/2, -60, usb_z-usb_plug_h/2]) cube([usb_plug_w, 60-board_reach, 50]);
    // lead windows: from the board edge out past the duct wall, plug row to the corner
    for (sx=[-1,1], sy=[-1,1]) {
        y0 = min(bh - plug_from_edge, lead_rise_y) - 2.5;
        translate([sx > 0 ? bh - eps : -bh - lead_win + eps, sy > 0 ? y0 : -bh - board_clr, post_h-under_clr])
            cube([lead_win, bh + board_clr - y0, 50]);
    }
}

module antenna_keepout() {
    if (ant_keep_r > 0)
        translate([ant_pos[0], ant_pos[1], -1]) cylinder(r=ant_keep_r, h=50);
}

module plate() {
    difference() {
        translate([-hs, -hs, 0]) cube([hole_sq, hole_sq, plate_t]);
        for (sx=[-1,1], sy=[-1,1])            // strap slots either side of the battery
            translate([sx*(batt_w/2+strap_t/2+0.3) - strap_t/2, sy*strap_y - strap_w/2, -1])
                cube([strap_t, strap_w, plate_t+2]);
        // lightening window between the straps (battery still sits on the edges)
        translate([-(batt_w/2-1.5), -(strap_y-strap_w/2-1.2), -1])
            cube([batt_w-3, 2*(strap_y-strap_w/2-1.2), plate_t+2]);
        antenna_keepout();
    }
}

module duct(m) {
    difference() {
        translate([m[0]*ms, m[1]*ms, 0]) ring(duct_id/2, duct_ro, duct_h);
        antenna_keepout();
    }
}

module clamp_tube(m) { translate([m[0]*ms, m[1]*ms, 0]) cylinder(r=clamp_ro, h=clamp_h); }

module clamp_cut(m, id=clamp_id) {
    c = [m[0]*ms, m[1]*ms, 0];
    out_a = atan2(m[1], m[0]);              // outward diagonal
    slot_a = out_a + 90;                    // slot a quarter turn round from the outer spoke
    translate(c) {
        translate([0,0,-1]) cylinder(d=id, h=50);
        rotate(slot_a) translate([0, -clamp_slot/2, -1]) cube([clamp_ro+1, clamp_slot, 50]);
    }
}

module arm(m)   { bar([m[0]*hs, m[1]*hs, 0], [m[0]*ms, m[1]*ms, 0], arm_w, arm_h); }

module spoke(m) {                           // clamp out to the duct's outer side
    r = duct_id/2 + duct_wall/2;
    bar([m[0]*ms, m[1]*ms, 0], [m[0]*(ms + r/sqrt(2)), m[1]*(ms + r/sqrt(2)), 0], spoke_w, arm_h);
}

// lead channel: from the clamp to just outside the board edge under the motor plug
// leads rise outside the side lobe (half-width board_lobe_base at the core edge), then cross over to the plug
lead_rise_y = max(bh - plug_from_edge, board_lobe_base + board_clr + lead_ch_w/2 + lead_wall);
function plug_pt(m) = [m[0]*(bh + 1.2), m[1]*lead_rise_y, 0];

module lead_channel(m, cut=false) {
    a = [m[0]*ms, m[1]*ms, 0];
    b = plug_pt(m);
    d = b - a; L = norm(d); ang = atan2(d[1], d[0]);
    ow = lead_ch_w + 2*lead_wall;
    translate(a) rotate(ang)
        if (!cut) translate([0, -ow/2, 0]) cube([L, ow, lead_ch_h]);
        else {
            translate([clamp_ro + 0.1, -lead_ch_w/2, lead_floor]) cube([L, lead_ch_w, 10]);       // channel
            translate([clamp_ro + 0.1, -lead_ch_w/2, -1]) cube([lead_hole_l, lead_ch_w, 10]);     // lead hole by the clamp
        }
}

module side_links() {
    for (s=[-1,1]) {
        // front / rear links on y = +/- ms
        translate([-(ms-duct_ro+1), s*ms - link_w/2, 0]) cube([2*(ms-duct_ro+1), link_w, link_h]);
        // left / right links on x = +/- ms
        translate([s*ms - link_w/2, -(ms-duct_ro+1), 0]) cube([link_w, 2*(ms-duct_ro+1), link_h]);
    }
}

module posts(add=true) {
    for (sx=[-1,1], sy=[-1,1]) translate([sx*hs, sy*hs, 0])
        if (add) cylinder(d=post_d, h=post_h, $fn=32);
        else translate([0,0,-1]) cylinder(d=pilot_d, h=post_h+2, $fn=24);
}

module frame() {
    difference() {
        union() {
            difference() {
                union() {
                    plate();
                    for (m=motors) { duct(m); arm(m); spoke(m); lead_channel(m); }
                    side_links();
                }
                keepout();
                for (m=motors) translate([m[0]*ms, m[1]*ms, -1]) cylinder(r=clamp_ro-eps, h=50);
            }
            for (m=motors) clamp_tube(m);
            posts(true);
        }
        for (m=motors) { clamp_cut(m); lead_channel(m, cut=true); }
        posts(false);
    }
}

// ---------- Fit coupon: clamps 6.8 / 6.9 / 7.0 (1 / 2 / 3 notches) and one post ----------
module coupon() {
    n = len(coupon_ids);
    L = n * coupon_pitch + 4;
    w = 2*clamp_ro + 2;
    difference() {
        union() {
            translate([-clamp_ro-1, -w/2, 0]) cube([L, w, plate_t]);
            for (i=[0:n-1]) translate([i*coupon_pitch, 0, 0]) cylinder(r=clamp_ro, h=clamp_h);
            translate([n*coupon_pitch - 3, 0, 0]) cylinder(d=post_d, h=post_h, $fn=32);
        }
        for (i=[0:n-1]) {
            translate([i*coupon_pitch, 0, 0]) {
                translate([0,0,-1]) cylinder(d=coupon_ids[i], h=50);
                rotate(90) translate([0, -clamp_slot/2, -1]) cube([clamp_ro+1, clamp_slot, 50]);
                // marks: i+1 notches in the strip's front edge
                for (k=[0:i]) translate([-2 + k*1.6 + 2.5, -w/2 - 0.57, -1]) rotate(45) cube([0.8, 0.8, 50]);
            }
        }
        translate([n*coupon_pitch - 3, 0, -1]) cylinder(d=pilot_d, h=post_h+2, $fn=24);
    }
}

// ---------- Ghosts for the assembly preview ----------
module assembly() {
    color("orange") frame();
    bz = post_h;
    color("green", 0.8) translate([0, 0, bz]) linear_extrude(board_t) polygon(board_pts);
    color("silver") translate([usb_pos[0]-4.5, -board_reach-0.5, bz+board_t]) cube([9, 7.5, 3.2]);   // USB-C
    color("white") for (m=motors) translate([m[0]*(bh-2.5)-2, m[1]*(bh-plug_from_edge)-2, bz+board_t]) cube([4, 4, 3]); // plugs
    color("gray", 0.5) translate([-bh, -bh, bz-1.3]) cube([board_w, board_w, 1.3]);                // bottom parts zone
    color("black") translate([ant_pos[0]-1.6, ant_pos[1]-0.8, bz+board_t]) cube([3.2, 1.6, 1.2]);   // antenna
    for (m=motors) translate([m[0]*ms, m[1]*ms, 9 - motor_l]) {
        color("gold") cylinder(d=motor_d, h=motor_l);
        color("cyan", 0.35) translate([0,0,motor_l+0.5]) cylinder(d=prop_d, h=1.5);
    }
    color("blue", 0.6) translate([-batt_w/2, -batt_l/2, -batt_t]) cube([batt_w, batt_l, batt_t]);
}

if (part == "frame") frame();
else if (part == "coupon") coupon();
else if (part == "assembly") assembly();
