#![no_std]
// The Python side supplies lowercased Unicode code points. Return spans, never
// references: Rust does not retain the input buffer or allocate Python objects.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct Span {
    begin: usize,
    end: usize,
    kind: u32,
}

fn classify(c: u32) -> u32 {
    match c {
        0x61..=0x7a | 0x30..=0x39 | 0xc0..=0x24f | 0x1e00..=0x1eff => 1,
        0x4e00..=0x9fff | 0x3040..=0x30ff | 0xac00..=0xd7af | 0xe00..=0xe7f => 2,
        _ => 0,
    }
}

fn scan(text: &[u32], output: &mut [Span]) -> usize {
    let mut count = 0;
    let mut begin = 0;
    let mut active = 0;
    for (end, k) in text.iter().copied().map(classify).chain(core::iter::once(0)).enumerate() {
        if k == active { continue; }
        if active != 0 && end - begin >= 2 {
            if let Some(slot) = output.get_mut(count) {
                *slot = Span { begin, end, kind: active };
                count += 1;
            } else {
                return usize::MAX;
            }
        }
        begin = end;
        active = k;
    }
    count
}

/// # Safety
/// Caller owns distinct, aligned arrays of len code points and cap spans.
/// Both remain valid until this synchronous call returns.
#[no_mangle]
pub unsafe extern "C" fn gx_scan(text: *const u32, len: usize, out: *mut Span, cap: usize) -> usize {
    if len == 0 { return 0; }
    if text.is_null() || out.is_null()
        || len > isize::MAX as usize / core::mem::size_of::<u32>()
        || cap > isize::MAX as usize / core::mem::size_of::<Span>() {
        return usize::MAX;
    }
    unsafe {
        scan(core::slice::from_raw_parts(text, len), core::slice::from_raw_parts_mut(out, cap))
    }
}
