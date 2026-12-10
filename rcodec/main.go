package main

import(
	"bytes"
	"compress/flate"
	"flag"
	"io"
	"os"
	"log"
)

func compress_video(frames [][]byte, width, height int) {
	rawSize, yuvSize := 0, 0
	for i, frame := range frames {
		rawSize += len(frame)
		Y := make([]byte, width*height)
		U := make([]float64, width*height)
		V := make([]float64, width*height)

		for j := 0; j < width*height; j++ {

			r, g, b := float64(frame[3*j]), float64(frame[3*j + 1]), float64(frame[3*j + 2])

			y := 0.299*r + 0.587*g + 0.114*b
			u := -0.169*r - 0.331*g + 0.449*b + 128
			v := 0.499*r - 0.418*g - 0.0813*b + 128

			Y[j] = uint8(y)
			U[j] = u
			V[j] = v
		}

		uDownSampled := make([]byte, width*height/4)
		vDownSampled := make([]byte, width*height/4)
		for x := 0; x < height; x += 2 {
			for y := 0; y < width; y += 2 {
				u := (U[x*width+y] + U[x*width+y+1] + U[(x+1)*width+y] + U[(x+1)*width+y+1]) / 4
				v := (V[x*width+y] + V[x*width+y+1] + V[(x+1)*width+y] + V[(x+1)*width+y+1]) / 4

				uDownSampled[x/2*width/2+y/2] = uint8(u)
				vDownSampled[x/2*width/2+y/2] = uint8(v)
			}

		}

		yuvFrame := make([]byte, len(Y) + len(uDownSampled) + len(vDownSampled))
		copy(yuvFrame, Y)
		copy(yuvFrame[len(Y):], uDownSampled)
		copy(yuvFrame[len(Y)+len(uDownSampled):], vDownSampled)
		frames[i] = yuvFrame
		yuvSize += len(yuvFrame)
	}
	log.Printf("[INFO]: raw format size     -- %d bytes\n", (rawSize))
	log.Printf("[INFO]: YUV420P format size -- %d bytes (%0.2f%% original size )\n", yuvSize, 100*float32(yuvSize)/float32(rawSize))

	if err := os.WriteFile("encoded.yuv", bytes.Join(frames, nil), 0644); err != nil {
		log.Fatal(err)
	}

	encoded := make([][]byte, len(frames))
	rleSize := 0

	for i := range frames {

		if i == 0 {
			encoded[i] = frames[i]
			continue
		}

		delta := make([]byte, len(frames[i]))
		for j := 0; j < len(delta); j++ {
			delta[j] = frames[i][j] - frames[i-1][j]
		}

		var rle []byte

		for j := 0; j < len(delta); {
			var count byte

			for count = 0;
			count < 255 && (j + int(count)) < len(delta) && delta[j+int(count)] == delta[j];
			count++ {}

			rle = append(rle, count)
			rle = append(rle, delta[j])

			j += int(count)
		}

		encoded[i] = rle
		rleSize += len(rle)
	}

	log.Printf("[INFO]: RLE size		-- %d bytes (%0.2f%% original size)", rleSize, 100*float32(rleSize)/float32(rawSize))

	var deflated bytes.Buffer

	w, err := flate.NewWriter(&deflated, flate.BestCompression)
	if err != nil {
		log.Fatal(err)
	}

	for i := range frames {
		if i == 0 {
			if _, err := w.Write(frames[i]); err != nil {
				log.Fatal(err)
			}
			continue
		}

		delta := make([]byte, len(frames[i]))
		for j := 0; j < len(delta); j++ {
			delta[j] = frames[i][j] - frames[i-1][j]
		}

		if _, err := w.Write(delta); err != nil {
			log.Fatal(err)
		}
	}

	if err := w.Close(); err != nil {
		log.Fatal(err)
	}

	deflatedSize := deflated.Len()
	log.Printf("[INFO]: DEFLATED size	-- %d bytes (%0.2f%% original size)", deflatedSize, 100*float32(deflatedSize)/float32(rawSize))

}



func main() {

	var width, height int
	flag.IntVar(&width, "width", 384, "width of the video")
	flag.IntVar(&height, "height", 216, "height of the video")
	flag.Parse()

	frames := make([][]byte, 0)

	for {
		// Read raw video frames from stdin. In rgb24 format, each pixel (r, g, b) is one byte
		// so the total size of the frame is width * height * 3.

		frame := make([]byte, width*height*3)

		// read the frame from stdin
		if _, err := io.ReadFull(os.Stdin, frame); err != nil {
			break
		}
		frames = append(frames, frame)
	}

	compress_video(frames, width, height)

}
