#!/usr/bin/env python3
"""Quick script to check what signals are available in SSRZ stream"""

import sys
sys.path.insert(0, 'src')

from ssrz_decoder import SSRZDecoder

# Open SSRZ file
print("[CHECK-SIGNALS] Opening SSRZ file...")
with open('test_data/FRA1060i.ssz', 'rb') as f:
    decoder = SSRZDecoder()
    
    # Process first few frames to get signal information
    frame_count = 0
    while frame_count < 20:
        data = f.read(4096)
        if not data:
            break
        
        messages = decoder.decode(data)
        for msg in messages:
            if hasattr(msg, 'md_gr') and hasattr(msg.md_gr, 'md_block'):
                try:
                    signals_block = msg.md_gr.md_block.lr_md_block.pb_signals_blk.signals
                    print("\n[CHECK-SIGNALS] ========================================")
                    print("[CHECK-SIGNALS] SSRZ Stream Signal Information:")
                    print("[CHECK-SIGNALS] ========================================")
                    for gnss_char, sig_list in signals_block.items():
                        if sig_list and len(sig_list) > 0:
                            signal_str = ', '.join(sig_list)
                            print(f"[CHECK-SIGNALS]   {gnss_char}: {signal_str}")
                            
                            # Explain signal codes
                            if gnss_char == 'G':  # GPS
                                l1_sigs = [s for s in sig_list if s.startswith('1')]
                                l2_sigs = [s for s in sig_list if s.startswith('2')]
                                l5_sigs = [s for s in sig_list if s.startswith('5')]
                                if l1_sigs:
                                    print(f"[CHECK-SIGNALS]      L1 ({1575.42}MHz): {', '.join(l1_sigs)}")
                                if l2_sigs:
                                    print(f"[CHECK-SIGNALS]      L2 ({1227.60}MHz): {', '.join(l2_sigs)} *** L2 AVAILABLE! ***")
                                if l5_sigs:
                                    print(f"[CHECK-SIGNALS]      L5 ({1176.45}MHz): {', '.join(l5_sigs)}")
                    
                    print("[CHECK-SIGNALS] ========================================\n")
                    
                    # We got the signal info, exit
                    sys.exit(0)
                except Exception as e:
                    print(f"[CHECK-SIGNALS] Error extracting signals: {e}")
            
            frame_count += 1

print("[CHECK-SIGNALS] No signal information found in first 20 frames")
