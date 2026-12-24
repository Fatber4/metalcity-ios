import QuartzCore
import SwiftUI
import MetalKit

struct MetalClearView: UIViewRepresentable {
    let isActive: Bool
    let onFPS: (Double) -> Void

    func makeCoordinator() -> Renderer {
        Renderer(onFPS: onFPS)
    }

    func makeUIView(context: Context) -> MTKView {
        let view = MTKView(frame: .zero, device: MTLCreateSystemDefaultDevice())
        view.delegate = context.coordinator
        view.colorPixelFormat = .bgra8Unorm
        view.clearColor = MTLClearColor(red: 0.035, green: 0.075, blue: 0.11, alpha: 1)
        view.preferredFramesPerSecond = 60
        view.enableSetNeedsDisplay = false
        view.isPaused = !isActive
        return view
    }

    func updateUIView(_ view: MTKView, context: Context) {
        context.coordinator.onFPS = onFPS
        view.isPaused = !isActive
    }

    final class Renderer: NSObject, MTKViewDelegate {
        var onFPS: (Double) -> Void
        private let commandQueue = MTLCreateSystemDefaultDevice()?.makeCommandQueue()
        private var intervalStart = CACurrentMediaTime()
        private var frameCount = 0

        init(onFPS: @escaping (Double) -> Void) {
            self.onFPS = onFPS
        }

        func draw(in view: MTKView) {
            guard
                let descriptor = view.currentRenderPassDescriptor,
                let drawable = view.currentDrawable,
                let commandBuffer = commandQueue?.makeCommandBuffer(),
                let encoder = commandBuffer.makeRenderCommandEncoder(descriptor: descriptor)
            else { return }

            encoder.endEncoding()
            commandBuffer.present(drawable)
            commandBuffer.commit()

            frameCount += 1
            let now = CACurrentMediaTime()
            let elapsed = now - intervalStart
            if elapsed >= 1 {
                let measuredFPS = Double(frameCount) / elapsed
                frameCount = 0
                intervalStart = now
                DispatchQueue.main.async { [weak self] in self?.onFPS(measuredFPS) }
            }
        }

        func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}
    }
}
