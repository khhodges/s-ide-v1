"""SPI-pin SDHC card model for local tests only; never imported by runtime RTL."""
from collections import deque


def crc(data, width, polynomial):
    result = 0
    for byte in data:
        for bit in range(7, -1, -1):
            feedback = (result >> (width - 1)) ^ (byte >> bit)
            result = (result << 1) & ((1 << width) - 1)
            if feedback & 1:
                result ^= polynomial
    return result


def data_packet(data, *, corrupt=False):
    check = crc(data, 16, 0x1021) ^ bool(corrupt)
    return [255, 0xfe, *data, check >> 8, check & 255]


class SDCardModel:
    """Independent serial decoder, CSD, CRCs and persistent in-memory sectors."""
    def __init__(self, device, *, fault=None, protected=False):
        self.d, self.fault, self.protected = device, fault, protected
        self.commands, self.writes, self.bad_command_crc = [], [], []
        self.sectors = {7: bytes((i * 37 + 11) & 255 for i in range(512))}
        self.initialized = False
        self.startup_clocks = 0
        self.selected = False
        self.queue = deque()
        self.packet = []
        self.receiving_write = None
        self.write_block = None
        self.stuck_busy = False

    def receive(self, byte):
        if self.receiving_write is not None:
            if self.receiving_write == [] and byte == 255:
                return
            self.receiving_write.append(byte)
            if len(self.receiving_write) == 515:
                token, *data = self.receiving_write
                payload = bytes(data[:512])
                checksum = (data[512] << 8) | data[513]
                valid = token == 0xfe and checksum == crc(payload, 16, 0x1021)
                accepted = valid and self.fault != "write_rejected"
                self.writes.append((self.write_block, payload, valid))
                if accepted:
                    self.sectors[self.write_block] = payload
                self.stuck_busy = self.fault == "write_busy"
                self.queue.extend([5 if accepted else 0x0b, 0, 0])
                if not self.stuck_busy:
                    self.queue.append(255)
                self.receiving_write = None
            return
        if not self.packet:
            if byte & 0xc0 != 0x40:
                return
        self.packet.append(byte)
        if len(self.packet) != 6:
            return
        packet, self.packet = self.packet, []
        number = packet[0] & 63
        argument = int.from_bytes(bytes(packet[1:5]), "big")
        self.commands.append((number, argument))
        if packet[5] != (crc(packet[:5], 7, 0x09) << 1 | 1):
            self.bad_command_crc.append(packet)
            self.queue.append(8)
            return
        if self.fault == "no_response":
            return
        idle = 0 if self.initialized else 1
        if number == 0:
            self.initialized = False
            self.queue.append(1)
        elif number == 8:
            self.queue.extend([9 if self.fault == "init_crc_status" else 1,
                               0, 0, 1, 0xaa if self.fault != "bad_r7" else 0xab])
        elif number == 55:
            self.queue.append(idle)
        elif number == 41:
            self.initialized = self.fault != "init_idle"
            self.queue.append(0 if self.initialized else 1)
        elif number == 58:
            ocr = 0x80ff8000 if self.fault == "sdsc" else 0xc0ff8000
            self.queue.extend([0, *ocr.to_bytes(4, "big")])
        elif number == 59:
            self.queue.append(4 if self.fault == "no_crc_support" else 0)
        elif number == 9:
            size = 65536 if self.fault == "sdxc" else 31
            value = (1 << 126) | (9 << 80) | (size << 48) | (int(self.protected) << 13)
            header = (value >> 8).to_bytes(15, "big")
            csd = header + bytes([crc(header, 7, 0x09) << 1 | 1])
            if self.fault == "csd_internal_crc":
                csd = csd[:-1] + bytes([csd[-1] ^ 2])
            self.queue.extend([0, *data_packet(csd, corrupt=self.fault == "csd_crc")])
        elif number == 17:
            self.queue.append(8 if self.fault == "command_crc_status" else
                              4 if self.fault == "read_status" else 0)
            if self.fault != "no_token":
                self.queue.extend(data_packet(
                    self.sectors.get(argument, bytes(512)),
                    corrupt=self.fault == "read_crc"))
        elif number == 24:
            self.queue.append(0)
            self.write_block = argument
            self.receiving_write = []
        elif number == 13:
            self.queue.extend([0, 1 if self.fault == "card_status" else 0])
        else:
            self.queue.append(4)

    async def run(self, ctx):
        d = self.d
        bits, incoming, outgoing = 0, 0, 255
        last_clock, last_select = 0, 1
        while True:
            # Sample settled pins once per source-clock tick. Simultaneous CS
            # deassertion/SCK suppression on abort is legal, not a broken
            # asynchronous-trigger event or a completed SPI byte.
            await ctx.tick()
            clock, select = ctx.get(d.sck), ctx.get(d.cs_n)
            if select:
                if clock and not last_clock:
                    self.startup_clocks += 1
                self.packet.clear()
                self.queue.clear()
                self.receiving_write = None
                bits, incoming, outgoing = 0, 0, 255
                ctx.set(d.miso, 1)
            else:
                if last_select:
                    bits, incoming = 0, 0
                    outgoing = 0 if self.fault == "sync_busy" or self.stuck_busy else 255
                    ctx.set(d.miso, outgoing >> 7)
                if clock and not last_clock:
                    incoming = (incoming << 1 | ctx.get(d.mosi)) & 255
                    bits += 1
                    if bits == 8:
                        self.receive(incoming)
                elif not clock and last_clock:
                    if bits == 8:
                        bits, incoming = 0, 0
                        outgoing = (self.queue.popleft() if self.queue else
                                    0 if self.stuck_busy or self.fault == "sync_busy"
                                    else 255)
                    ctx.set(d.miso, (outgoing >> (7 - bits)) & 1)
            last_clock, last_select = clock, select


class SDBus:
    def __init__(self, ctx, device):
        self.ctx, self.d, self.p = ctx, device, device.bus

    async def write(self, address, value, *, valid=True):
        c, p = self.ctx, self.p
        c.set(p.address, address)
        c.set(p.wdata, value)
        c.set(p.write, 1)
        assert c.get(p.ready)
        assert bool(c.get(p.error)) == (not valid), (hex(address), value, c.get(p.error))
        await c.tick()
        c.set(p.write, 0)

    async def read(self, address, *, valid=True):
        c, p = self.ctx, self.p
        c.set(p.address, address)
        c.set(p.read, 1)
        assert c.get(p.ready)
        assert bool(c.get(p.error)) == (not valid), hex(address)
        await c.tick()
        c.set(p.read, 0)
        assert c.get(p.rvalid)
        assert bool(c.get(p.rerror)) == (not valid)
        return c.get(p.rdata)

    async def complete(self, error=0, *, limit=50000):
        for _ in range(limit):
            if self.ctx.get(self.d.done):
                break
            await self.ctx.tick()
        else:
            raise AssertionError("SD operation did not terminate")
        assert not self.ctx.get(self.d.busy)
        assert self.ctx.get(self.d.error) == error, self.ctx.get(self.d.error)
        assert self.ctx.get(self.d.cs_n) == 1
        assert self.ctx.get(self.d.sck) == 0
