# Spec 06: Atomic Rollbacks & System Snapshots

## Goal & Motivation

Make Arch system updates genuinely reversible even when a rolling update breaks `glibc`, `mesa`, `systemd`, `grub`, or the entire Hyprland stack together — eliminating reliance on fragile partial `pacman -U` downgrades.

## Current State

- Host storage layout (inspected on this T480):
  - `/`: `/dev/mapper/volgroup0-lv_root` (`ext4`, 98 GiB, 22 GiB used, **LVM**)
  - `/home`: `/dev/mapper/volgroup0-lv_home` (`ext4`, 2.0 TiB, **LVM**)
  - `/boot`: `/dev/nvme0n1p2` (`ext4`, 974 MiB, outside LVM)
- `bin/.local/bin/sys-update:59-75` generates `~/.local/state/sys-update/rollback.sh` from `/var/cache/pacman/pkg/` for `WATCH` packages only (Issue `#3`).
  - Partial downgrades can fail with soname mismatches if transitive dependencies also updated.
  - `paccache.timer` keeps 3 versions, which helps for single-package downgrades but doesn't snapshot `/etc` or `/usr` atomically.

## Proposed Design

Because `/` is currently **`ext4` on LVM** (not Btrfs), this spec defines **two tracks**:
1. **Track A (Immediate, zero-reinstall):** Pre-update **LVM snapshots** integrated into `sys-update` (plus `/boot` backup), OR `timeshift` in RSYNC mode if no unallocated extents exist in `volgroup0`.
2. **Track B (Future reinstall blueprint):** **Btrfs + `snapper` + `snap-pac` + `grub-btrfs`** for instant bootable snapshots directly from GRUB.

---

### Track A: Immediate Snapshots on Current LVM + `ext4`

#### Prerequisites Check
Run `sudo vgs volgroup0` to inspect `VFree`:
- **If `VFree >= 15 GiB` (LVM snapshots ready immediately):**
  - Before `paru -Syu`, `sys-update` creates a point-in-time LVM snapshot of `volgroup0/lv_root` (e.g., `10 GiB` COW space, named `snap_pre_YYYYMMDD_HHMM`) and backs up `/boot` to `/var/backups/boot-pre-update/` (since `/boot` is on `/dev/nvme0n1p2`, outside LVM!).
  - Keep only the last 1–2 snapshots (delete older ones *after* a successful post-reboot `sys-update check` so COW space never fills up and invalidates the LV!).
  - **Rollback procedure** (from TTY or Arch live USB):
    ```bash
    # Restore the matching /boot from inside the snapshot. The live copy may be newer:
    sudo mount -o ro /dev/volgroup0/snap_pre_YYYYMMDD_HHMM /mnt
    sudo rsync -aHAXx --delete --exclude=/lost+found /mnt/var/backups/boot-pre-update/ /boot/
    sudo umount /mnt
    # Restores / to the exact pre-update block state on next boot:
    sudo lvconvert --merge volgroup0/snap_pre_YYYYMMDD_HHMM
    sudo reboot
    ```
  - **Safety guard in `sys-update`:**
    - Check `lvs -o snap_percent` in `sys-update check` and warn loudly if any LVM snapshot exceeds 70% full (a 100% full LVM snapshot becomes invalid).
    - Auto-prompt to remove the verified pre-update snapshot once `sys-update check` passes after reboot.

- **If `VFree < 15 GiB`:**
  - Option 1: Shrink `lv_home` slightly from a live USB (e.g., by 30 GiB out of 1.8 TiB free) using `lvreduce --resizefs` to carve out snapshot extents in `volgroup0`.
  - Option 2 (no partition changes): Use **`timeshift`** (AUR `timeshift` + `timeshift-autosnap` in **RSYNC** mode) storing snapshots under `/home/timeshift` (on the 1.8 TiB free `/home` volume, excluding `/home/**`), triggered automatically by `sys-update` before `paru -Syu`.

#### `sys-update` Integration (Track A)
- Add `sys-update snapshot` / automatic pre-update hook inside `do_update()` before `paru -Syu`.
- Record the snapshot name + exact rollback command in `~/.local/state/sys-update/last-snapshot.txt` (printed clearly on `sys-update verify` failure alongside `rollback.sh`).
- Document the exact recovery steps in `README.md` ("When things break") and `CHEATSHEET.md`.

---

### Track B: Future Reinstall Blueprint (Btrfs + Snapper + `grub-btrfs`)

If this machine (or a new Arch laptop) is ever reinstalled fresh:
- Format `/` as **Btrfs** with standard Arch subvolumes (`@`, `@home`, `@var_log`, `@var_cache_pacman_pkg`, `@snapshots`).
- Install `snapper`, `snap-pac`, `grub-btrfs`, `inotify-tools`.
- `snap-pac` creates automatic pre/post Btrfs snapshots around every `pacman` / `paru` transaction with zero manual steps.
- `grub-btrfsd.service` automatically adds read-only snapshots to the GRUB boot menu so a broken update is recoverable in one reboot without a live USB.
- Track `system/etc/snapper/configs/root` in `system/` once adopted.

## Dotfiles Changes (Track A)

| Action | File |
|---|---|
| Edit | `bin/.local/bin/sys-update` — add pre-update snapshot step (LVM or Timeshift), snapshot usage warning in `post_check`, and post-check cleanup helper |
| Edit | `README.md`, `CHEATSHEET.md` — add snapshot rollback section under "When things break" |
| Add | `system/etc/pacman.d/hooks/05-boot-backup.hook`, `system/usr/local/bin/boot-backup` — auto-rsync `/boot` to `/var/backups/boot-pre-update` on kernel/microcode/initramfs upgrades. Numbered `05`, not `95`: mkinitcpio's `60-mkinitcpio-remove.hook` deletes the old kernel from `/boot` in the same PreTransaction phase |

## Verification

- [ ] `sudo vgs volgroup0` confirmed; Track A backend (LVM snapshot vs Timeshift RSYNC) chosen based on `VFree`.
- [ ] Dry-run pre-update snapshot creates cleanly and `/boot` backup matches running kernel.
- [ ] `sys-update check` reports snapshot health/space and offers cleanup once the new boot is verified healthy.
- [ ] Rollback procedure is documented clearly enough to execute from a bare TTY (`Ctrl+Alt+F2`).
