"""Maintenance-selected CSI1/CSI2/CSI3 transport. No raw command grants.

Header: magic(4), operation(1), image(1), reserved-zero(2), epoch BE(4),
length BE(4). BEGIN=1, FINISH=2, START=3, ABORT=4. BEGIN's epoch names
the current epoch; acceptance increments it. Other operations name the new
epoch. CSI3 runtime-metadata mode adds six little-endian 32-bit metadata words
(three root Namespace GT words, Boot.Thread entry GT, SYSTEM slot, SR slot) before the
32-byte SHA-256 digest and 131072 raw little-endian image bytes.
"""
from amaranth import Array, Cat, Const, Elaboratable, Module, Mux, Signal
from .starter_lifecycle import StarterLifecycle

MAGIC = b"CSI1"
IMAGE_BYTES = 65536
COMBINED_IMAGE_BYTES = 131072


def command(op, image, epoch, length=0, *, general_image=False, combined_image=False):
    if combined_image and not general_image:
        raise ValueError("CSI3 requires general-image admission")
    magic = b"CSI3" if combined_image else b"CSI2" if general_image else MAGIC
    return magic + bytes((op, image, 0, 0)) + epoch.to_bytes(4, "big") + length.to_bytes(4, "big")


class StarterTransport(Elaboratable):
    def __init__(self, *, clock_hz, general_image=False, combined_image=False,
                 boot_metadata_frame=False):
        # CSI2/legacy CSI3: BEGIN header, 32-byte SHA256 (big endian), image.
        # Optional runtime CSI3 metadata precedes the digest and is not auth.
        if combined_image and not general_image:
            raise ValueError("CSI3 requires general-image admission")
        if boot_metadata_frame and not combined_image:
            raise ValueError("Boot metadata framing requires CSI3")
        self.general_image = general_image
        self.combined_image = combined_image
        self.boot_metadata_frame = boot_metadata_frame
        self.image_bytes = COMBINED_IMAGE_BYTES if combined_image else IMAGE_BYTES
        self.expected_digest = Signal(256)
        self.digest_valid = Signal()
        self.boot_namespace = Signal(96)
        self.boot_thread_gt = Signal(32)
        self.system_slot = Signal(13)
        self.sr_slot = Signal(13)
        self.boot_metadata_valid = Signal()
        self.control = StarterLifecycle(image_words=self.image_bytes // 4,
                                        combined_image=combined_image)
        self.maintenance = Signal()
        self.valid = Signal()
        self.byte = Signal(8)
        self.error = Signal()
        self.image = Signal()
        self.rejected = Signal(32)
        self.clock_hz = clock_hz
        self.tx_req = Signal()
        self.tx_byte = Signal(8)
        self.tx_last = Signal()
        self.tx_ack = Signal()
        # Outcome of the actual header/lifecycle acceptance edge. Framed
        # adapters must use this, not infer command success from raw STATUS.
        self.response_valid = Signal()
        self.response_accepted = Signal()
        self.response_operation = Signal(8)

    def elaborate(self, platform):
        m = Module()
        ctl = m.submodules.lifecycle = self.control
        header = Signal(128)
        count = Signal(4)
        data_mode = Signal()
        metadata_mode = Signal()
        metadata_word_index = Signal(3)
        digest_mode = Signal()
        digest_count = Signal(5)
        left = Signal(range(self.image_bytes + 1))
        word = Signal(32)
        byte_index = Signal(2)
        index = Signal(32)
        idle = Signal(range(self.clock_hz * 2 + 1))
        active = (ctl.state == ctl.LOADING) | (ctl.state == ctl.VERIFYING) | (ctl.state == ctl.READY)
        complete = Signal()
        frame = Signal(128)
        op, image, epoch, length = frame[88:96], frame[80:88], frame[32:64], frame[:32]
        magic = b"CSI3" if self.combined_image else b"CSI2" if self.general_image else MAGIC
        valid_header = ((frame[96:] == int.from_bytes(magic, "big")) &
                        (frame[64:80] == 0) &
                        ((image == 0) if self.general_image else (image < 2)))
        epoch_ok = epoch == ctl.epoch
        timeout = idle == self.clock_hz * 2
        m.d.comb += [
            frame.eq(Cat(self.byte, header[:120])),
            ctl.begin_authorized.eq(self.maintenance),
            ctl.start_authorized.eq(self.maintenance),
            ctl.start_epoch.eq(epoch),
            ctl.word_index.eq(index),
            ctl.word_data.eq(Cat(word[:24], self.byte)),
        ]
        # Loss of physical authorization fails an unfinished replacement.
        # It never resets or renews an already running watchdog.
        with m.If(active & (~self.maintenance | self.error | timeout)):
            m.d.comb += ctl.abort.eq(1)
        with m.If(~self.maintenance | self.error | timeout):
            m.d.sync += [
                count.eq(0), data_mode.eq(0), metadata_mode.eq(0),
                metadata_word_index.eq(0), digest_mode.eq(0),
                self.digest_valid.eq(0), self.boot_metadata_valid.eq(0),
                self.boot_namespace.eq(0), self.boot_thread_gt.eq(0),
                self.system_slot.eq(0), self.sr_slot.eq(0), idle.eq(0)]
        with m.Else():
            with m.If(self.valid):
                m.d.sync += idle.eq(0)
                with m.If(digest_mode):
                    m.d.sync += [
                        self.expected_digest.eq(Cat(self.byte, self.expected_digest[:248])),
                        digest_count.eq(digest_count + 1)]
                    with m.If(digest_count == 31):
                        m.d.sync += [digest_mode.eq(0), data_mode.eq(1),
                                     self.digest_valid.eq(1)]
                with m.Elif(data_mode):
                    m.d.sync += [word.word_select(byte_index, 8).eq(self.byte),
                                 byte_index.eq(byte_index + 1), left.eq(left - 1)]
                    with m.If(byte_index == 3):
                        m.d.comb += ctl.word_valid.eq(1)
                        m.d.sync += index.eq(index + 1)
                    with m.If(left == 1):
                        m.d.sync += data_mode.eq(0)
                with m.Elif(metadata_mode):
                    m.d.sync += word.word_select(byte_index, 8).eq(self.byte)
                    with m.If(byte_index == 3):
                        with m.If(metadata_word_index == 5):
                            m.d.sync += [
                                self.sr_slot.eq(Mux(
                                    (Cat(word[:24], self.byte) >> 13) == 0,
                                    word[:13], 0)),
                                self.boot_metadata_valid.eq(1),
                                metadata_mode.eq(0), digest_mode.eq(1),
                                digest_count.eq(0), byte_index.eq(0),
                                metadata_word_index.eq(0), word.eq(0)]
                        with m.Else():
                            with m.If(metadata_word_index < 3):
                                m.d.sync += self.boot_namespace.word_select(
                                    metadata_word_index, 32).eq(
                                        Cat(word[:24], self.byte))
                            with m.Elif(metadata_word_index == 3):
                                m.d.sync += self.boot_thread_gt.eq(
                                    Cat(word[:24], self.byte))
                            with m.Else():
                                m.d.sync += self.system_slot.eq(Mux(
                                    (Cat(word[:24], self.byte) >> 13) == 0,
                                    word[:13], 0))
                            m.d.sync += [
                                metadata_word_index.eq(metadata_word_index + 1),
                                byte_index.eq(0), word.eq(0)]
                    with m.Else():
                        m.d.sync += byte_index.eq(byte_index + 1)
                with m.Else():
                    m.d.sync += [header.eq(frame), count.eq(count + 1)]
                    with m.If(count == 15):
                        m.d.comb += complete.eq(1)
            with m.Elif(data_mode | metadata_mode | digest_mode | (count != 0)):
                m.d.sync += idle.eq(idle + 1)

        with m.If(complete):
            with m.If(valid_header & (op == 0) & (length == 0)):
                pass  # Read-only status; no epoch grant or lifecycle transition.
            with m.Elif(valid_header & epoch_ok):
                with m.Switch(op):
                    with m.Case(1):
                        with m.If(length == self.image_bytes):
                            m.d.comb += ctl.begin.eq(1)
                            with m.If(ctl.begin_accepted):
                                m.d.sync += [
                                    self.image.eq(image), data_mode.eq(not self.general_image),
                                    metadata_mode.eq(self.boot_metadata_frame),
                                    digest_mode.eq(self.general_image and
                                                   not self.boot_metadata_frame),
                                    digest_count.eq(0),
                                    self.expected_digest.eq(0), self.digest_valid.eq(0),
                                    self.boot_metadata_valid.eq(0),
                                    self.boot_namespace.eq(0),
                                    self.boot_thread_gt.eq(0),
                                    self.system_slot.eq(0), self.sr_slot.eq(0),
                                    left.eq(self.image_bytes), index.eq(0),
                                    byte_index.eq(0), metadata_word_index.eq(0),
                                    word.eq(0)]
                            with m.Else():
                                m.d.sync += self.rejected.eq(self.rejected + 1)
                        with m.Else():
                            m.d.sync += self.rejected.eq(self.rejected + 1)
                    with m.Case(2, 3, 4):
                        with m.If((length == 0) & (image == self.image)):
                            with m.Switch(op):
                                with m.Case(2):
                                    m.d.comb += ctl.finish.eq(1)
                                with m.Case(3):
                                    m.d.comb += ctl.start.eq(1)
                                with m.Case(4):
                                    m.d.comb += ctl.abort.eq(1)
                        with m.Else():
                            m.d.sync += self.rejected.eq(self.rejected + 1)
                    with m.Default():
                        m.d.sync += self.rejected.eq(self.rejected + 1)
                        with m.If(active):
                            m.d.comb += ctl.abort.eq(1)
            with m.Else():
                m.d.sync += self.rejected.eq(self.rejected + 1)
                # A malformed active transaction cannot be resumed as data.
                with m.If(active & ~valid_header):
                    m.d.comb += ctl.abort.eq(1)

        header_accepted = Signal()
        m.d.comb += header_accepted.eq(
            valid_header & (
                ((op == 0) & (length == 0)) |
                (epoch_ok & (
                    ((op == 1) & ctl.begin_accepted) |
                    ((op == 2) & (length == 0) & (image == self.image) &
                     (ctl.state == ctl.LOADING) &
                     (ctl.words_received == self.image_bytes // 4)) |
                    ((op == 3) & (length == 0) & (image == self.image) &
                     ctl.start_accepted) |
                    ((op == 4) & (length == 0) & (image == self.image) &
                     active)))))
        m.d.sync += self.response_valid.eq(complete)
        with m.If(complete):
            m.d.sync += [self.response_accepted.eq(header_accepted),
                         self.response_operation.eq(op)]

        # Frozen status frames, serialized independently of command reception.
        # CS, state, selected image, epoch BE. No validation-success input.
        # STATUS=0 is read-only, including while READY. It lets a reconnected
        # trusted controller discover the current volatile transaction epoch.
        status_request = complete & valid_header & (op == 0) & (length == 0)
        last_state = Signal(3, init=7)
        tx_index = Signal(3)
        snapshot = Signal(64)
        busy = Signal()
        m.d.comb += [
            self.tx_req.eq(busy), self.tx_last.eq(tx_index == 7),
            self.tx_byte.eq(Array(snapshot[i:i+8] for i in range(56, -1, -8))[tx_index]),
        ]
        with m.If(~busy & ((ctl.state != last_state) | status_request)):
            m.d.sync += [
                snapshot.eq(Cat(ctl.epoch, self.image, Const(0, 7),
                                ctl.state, Const(0, 5), Const(0x4353, 16))),
                last_state.eq(ctl.state), tx_index.eq(0), busy.eq(1)]
        with m.Elif(busy & self.tx_ack):
            with m.If(tx_index == 7):
                m.d.sync += busy.eq(0)
            with m.Else():
                m.d.sync += tx_index.eq(tx_index + 1)
        return m
