# Foundations

    - Digital Video Introduction (github.com/leandromoreira/digital_video_introduction): a free, hands-on primer covering codecs, color, frame types, and how H.264 works. Probably the best first stop.
    - Understanding Compression by Colt McAnlis and Aleks Haecky: a readable book on compression concepts without heavy math.
    - Introduction to Data Compression by Khalid Sayood: the standard textbook if you want theory (Huffman, arithmetic coding, transforms, quantization).

# Image formats

    - Cloudinary’s “Image Optimization” ebook by Jon Sneyers (free online): practical and thorough on JPEG, WebP, AVIF, and JPEG XL. Sneyers co-created JPEG XL and FLIF.
    - “PNG: The Definitive Guide”, free online, for lossless compression details.

# Video codecs

    - Iain Richardson’s “The H.264 Advanced Video Compression Standard” (or his shorter “Video Codec Design”): a clear walkthrough of how modern codecs work.
    - Netflix Tech Blog: excellent writing on per-title encoding, VMAF quality metrics, and AV1 deployment.
    - Facebook/Meta, YouTube, and Mozilla engineering blogs: good for real-world codec tradeoffs.
    - AV1 spec and Argon Design’s AV1 overview: for the current state of the art.

# Hands-on practice

    - FFmpeg documentation and wiki (especially the H.264 and H.265 encoding guides): learn CRF, presets, two-pass encoding.
    - Handbrake or x264/x265/SVT-AV1 command-line tools to experiment with settings.
    - Compare quality metrics like PSNR, SSIM, and VMAF (Netflix’s open-source tool) to see what your settings actually do.
