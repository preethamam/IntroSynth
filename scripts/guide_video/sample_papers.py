"""The sample papers of the guide's video. They were written for it and are not real studies, but the works that they cite are real.

python sample_papers.py <folder> makes the PDFs with Microsoft Edge.
"""
import html

WORKS = {
    "lecun": "Y. LeCun, Y. Bengio, G. Hinton, Deep learning, Nature 521 (2015) 436–444.",
    "resnet": "K. He, X. Zhang, S. Ren, J. Sun, Deep residual learning for image recognition, in: Proc. IEEE Conf. Computer Vision and Pattern Recognition, 2016, pp. 770–778.",
    "unet": "O. Ronneberger, P. Fischer, T. Brox, U-Net: Convolutional networks for biomedical image segmentation, in: Medical Image Computing and Computer-Assisted Intervention, 2015, pp. 234–241.",
    "fcn": "J. Long, E. Shelhamer, T. Darrell, Fully convolutional networks for semantic segmentation, in: Proc. IEEE Conf. Computer Vision and Pattern Recognition, 2015, pp. 3431–3440.",
    "gan": "I. Goodfellow, J. Pouget-Abadie, M. Mirza, B. Xu, D. Warde-Farley, S. Ozair, A. Courville, Y. Bengio, Generative adversarial networks, Communications of the ACM 63 (2020) 139–144.",
    "cha2017": "Y.-J. Cha, W. Choi, O. Büyüköztürk, Deep learning-based crack damage detection using convolutional neural networks, Computer-Aided Civil and Infrastructure Engineering 32 (2017) 361–378.",
    "cha2018": "Y.-J. Cha, W. Choi, G. Suh, S. Mahmoudkhani, O. Büyüköztürk, Autonomous structural visual inspection using region-based deep learning for detecting multiple damage types, Computer-Aided Civil and Infrastructure Engineering 33 (2018) 731–747.",
    "edges": "I. Abdel-Qader, O. Abudayyeh, M.E. Kelly, Analysis of edge-detection techniques for crack identification in bridges, Journal of Computing in Civil Engineering 17 (2003) 255–263.",
    "road": "L. Zhang, F. Yang, Y.D. Zhang, Y.J. Zhu, Road crack detection using deep convolutional neural network, in: IEEE International Conference on Image Processing, 2016, pp. 3708–3712.",
    "deepcrack": "Q. Zou, Z. Zhang, Q. Li, X. Qi, Q. Wang, S. Wang, DeepCrack: Learning hierarchical convolutional features for crack detection, IEEE Transactions on Image Processing 28 (2019) 1498–1512.",
    "spencer": "B.F. Spencer, V. Hoskere, Y. Narazaki, Advances in computer vision-based civil infrastructure inspection and monitoring, Engineering 5 (2019) 199–222.",
    "augment": "C. Shorten, T.M. Khoshgoftaar, A survey on image data augmentation for deep learning, Journal of Big Data 6 (2019) 60.",
    "forest": "Y. Shi, L. Cui, Z. Qi, F. Meng, Z. Chen, Automatic road crack detection using random structured forests, IEEE Transactions on Intelligent Transportation Systems 17 (2016) 3434–3445.",
    "compare": "S. Dorafshan, R.J. Thomas, M. Maguire, Comparison of deep convolutional neural networks and edge detectors for image-based crack detection in concrete, Construction and Building Materials 186 (2018) 1031–1045.",
}

# (file, title, paragraphs of the introduction with the works in braces). The [7] in the last paper is a misprint on purpose, to show a citation that needs a check
PAPERS = [
    ("Finding cracks in bridge photographs.pdf", "Finding Cracks in Bridge Photographs: A Sample Paper", [
        "Bridges age, and cracks are among the first signs that an inspector can see. Most inspections still depend on people who walk or climb along the structure and write down what they notice. This work is slow and sometimes dangerous, and two inspectors may judge the same crack differently. Cameras promise a faster and more regular record of the condition of a structure {spencer}.",
        "The first computer methods searched photographs for sharp changes of brightness. A comparison of four edge detectors on images of concrete bridges found that the fast Haar transform gave the most reliable results {edges}. Such methods need no training images, but shadows, stains and joints also have edges, so they raise many false alarms.",
        "Learning from examples has changed the field. Deep networks find useful features by themselves instead of relying on rules written by hand {lecun}. A convolutional network trained on small image tiles recognised cracks in concrete under very different light {cha2017}. In a direct comparison, trained networks found finer cracks than edge detectors did {compare}.",
        "Two problems remain for daily use. Networks trained on one structure often fail on another, and few inspection teams have thousands of labelled photographs. This sample paper describes how a small team could build a useful detector from a few hundred images.",
    ], ["Collecting the photographs", "We imagine a team that photographs one bridge on three days with different weather. Every photograph is cut into square tiles, and two people label each tile."]),
    ("Outlining cracks pixel by pixel.pdf", "Outlining Cracks Pixel by Pixel: A Sample Paper", [
        "Knowing that a photograph shows a crack is only the beginning. Engineers also want to know how long and how wide it is, because these numbers decide whether a repair can wait. For this, a program must mark every pixel that belongs to the crack.",
        "Fully convolutional networks made such marking practical, since they give a label to each pixel of an image of any size {fcn}. The U-Net design added direct links between its early and late layers and learned well from few medical images {unet}. Both ideas soon reached civil engineering. DeepCrack combines features from several scales, which helps to keep thin cracks connected {deepcrack}.",
        "Older learning methods are still worth a look. Random structured forests use the local structure of crack pixels and run quickly on an ordinary computer {forest}. They depend, however, on features that were chosen by hand, while deep networks learn theirs {lecun, resnet}.",
        "What most studies leave open is how good the labels have to be. Drawing the outline of a crack takes minutes, and two people rarely draw the same line. This sample paper asks how much a segmentation network suffers when its labels are made in a hurry.",
    ], ["Drawing the labels", "In this invented experiment, three people outline the same cracks twice: once with care and once within thirty seconds."]),
    ("More training images for crack detection.pdf", "More Training Images for Crack Detection: A Sample Paper", [
        "A detector is only as good as the images that it has seen. Photographs of damaged structures are hard to collect, because owners seldom publish them and serious damage is rare. As a result, crack collections are small, and undamaged surfaces outnumber cracked ones.",
        "The simplest remedy is to change the images that one already has. Turning, cropping and recolouring photographs gives a network more variety and reduces overfitting {augment}. These steps cost nothing, but they never show a kind of crack that was missing from the start.",
        "Generative adversarial networks go further. Two networks compete: one makes images, and the other tries to tell them from real ones, until the made-up images look convincing {gan}. In principle, such a pair could supply rare cracks on demand. Whether these images help a detector has to be tested on real photographs, for example with the networks used for concrete {cha2017} or for roads {road}.",
        "It is still unclear how many artificial images are useful and when they begin to mislead. This sample paper compares simple changes with generated images for a small collection of bridge photographs.",
    ], ["Mixing real and made-up images", "We imagine five training sets with the same real photographs and a growing share of generated ones."]),
    ("From detection to inspection.pdf", "From Crack Detection to Bridge Inspection: A Sample Paper", [
        "Research on crack detection is judged by its scores, but an inspector needs decisions. A useful system must say where the damage is, what kind it is, and whether it has grown since the last visit.",
        "Several steps in this direction exist. A region-based network located five types of damage, including corrosion of steel and concrete cracks, in nearly real time {cha2018}. On roads, networks trained on photographs from an ordinary phone outperformed methods with hand-made features {road}. A broad review of vision-based inspection stresses that single images must be linked to the parts of a structure before they can support a decision {spencer}. The same review describes how far the field still is from automatic inspection [7].",
        "Speed matters as well. Deeper networks tend to be more accurate, and residual connections made very deep ones possible to train {resnet}, but a drone or a phone has little computing power. Few studies report how long their method takes in the field.",
        "What is missing is a test under working conditions, from the photograph to the inspection report. This sample paper outlines such a test and lists what should be measured.",
    ], ["Planning the field test", "The planned test covers one bridge, two inspectors and one program, which all judge the same forty places."]),
]


def page(title, paragraphs, more):
    """One paper as HTML, with its references numbered in the order of the text."""
    order = []

    def cite(text):
        parts = text.split("{")
        done = [html.escape(parts[0])]
        for part in parts[1:]:
            names, rest = part.split("}")
            numbers = []
            for name in names.split(", "):
                if name not in order:
                    order.append(name)
                numbers.append(str(order.index(name) + 1))
            done.append(f"[{', '.join(numbers)}]{html.escape(rest)}")
        return "".join(done)

    text = "".join(f"<p>{cite(paragraph)}</p>" for paragraph in paragraphs)
    works = "".join(f"<p class=ref>[{number}] {html.escape(WORKS[name])}</p>" for number, name in enumerate(order, 1))
    return f"""<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title><style>
@page {{ size: A4; margin: 22mm 20mm }} body {{ font: 10.5pt/1.42 'Times New Roman', serif; text-align: justify }}
h1 {{ font-size: 18pt; text-align: center; line-height: 1.2; margin: 0 0 6pt }} h2 {{ font-size: 12pt; margin: 14pt 0 4pt; break-after: avoid }} p {{ margin: 0 0 7pt }}
.by {{ text-align: center }} .ref {{ margin: 0 0 3pt; padding-left: 18pt; text-indent: -18pt; font-size: 9.5pt }}</style>
<h1>{html.escape(title)}</h1><p class=by>Written for the guide of IntroSynth. This is not a real study.</p>
<h2>Abstract</h2><p>This short text was written to show how IntroSynth works. It has an introduction, a section and a list of references, like a research paper. The study in it is invented; the cited works exist.</p>
<h2>1. Introduction</h2>{text}<h2>2. {more[0]}</h2><p>{more[1]}</p>
<h2>3. Conclusion</h2><p>There are no results, because this is only a sample.</p><h2>References</h2>{works}"""


if __name__ == "__main__":
    import os
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    edge = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
    folder = Path(sys.argv[1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        for name, *paper in PAPERS:
            source = Path(work) / "paper.html"
            source.write_text(page(*paper), encoding="utf-8")
            subprocess.run([edge, "--headless", "--disable-gpu", f"--user-data-dir={work}/edge", "--no-pdf-header-footer", f"--print-to-pdf={folder / name}", source.as_uri()], check=True, capture_output=True, timeout=60)
            print(name)
