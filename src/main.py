import sys
import torch
import numpy as np
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QPushButton, QLabel, QFileDialog, QHBoxLayout, QComboBox, QLineEdit, QDialog, QFormLayout, QDialogButtonBox)
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtCore import Qt
from torchvision.ops import nms
from PIL import ImageDraw, Image, ImageFont
from PIL.ImageQt import ImageQt
from ultralytics import YOLO, RTDETR
from io import BytesIO


# Load YOLO models
def load_model(model_path):
    return YOLO(model_path)

def load_model_detr(model_path):
    return RTDETR(model_path)


# Ensemble model that combines predictions from multiple models
def ensemble_predictions(models, image_path):
    # Preprocess the image (YOLO models accept image paths directly)
    image = image_path

    all_boxes, all_scores, all_labels = [], [], []

    for model in models:
        results = model(image)  # YOLO inference
        boxes = results[0].boxes.xyxy  # Bounding boxes (xyxy format)
        scores = results[0].boxes.conf  # Confidence scores
        labels = results[0].boxes.cls  # Class labels

        all_boxes.append(boxes)
        all_scores.append(scores)
        all_labels.append(labels)

    # Concatenate results from all models
    stacked_boxes = torch.cat(all_boxes, dim=0)
    stacked_scores = torch.cat(all_scores, dim=0)
    stacked_labels = torch.cat(all_labels, dim=0)

    # Apply Non-Maximum Suppression (NMS)
    keep_indices = nms(stacked_boxes, stacked_scores, iou_threshold=0.4)
    return stacked_boxes[keep_indices], stacked_scores[keep_indices], stacked_labels[keep_indices]


# Open image and return as PyQt image
def open_image(image_path):
    image = Image.open(image_path)
    image = image.convert("RGB")
    return image


# Convert image to QPixmap
def pil_to_pixmap(pil_image):
    image = np.array(pil_image)
    height, width, channel = image.shape
    bytes_per_line = 3 * width
    q_image = QImage(image.data, width, height, bytes_per_line, QImage.Format.Format_RGB888)
    return QPixmap(q_image)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Concealed Object Detection")
        self.setGeometry(100, 100, 900, 600)
        # Load models from models directory
        import os
        models_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'models')
        self.models = [load_model(os.path.join(models_dir, 'v8x.pt')),
                       load_model(os.path.join(models_dir, 'v8x_custom.pt')),
                       load_model(os.path.join(models_dir, 'v9c.pt')),
                       load_model(os.path.join(models_dir, 'v10m.pt')),
                       load_model_detr(os.path.join(models_dir, 'detr.pt'))]  # Load your models
        self.image_path = None
        self.image = None
        self.an_img = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        self.title_label = QLabel("Concealed Object Detection App")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_label)

        self.upload_button = QPushButton("Upload Image")
        self.upload_button.clicked.connect(self.upload_image)
        layout.addWidget(self.upload_button)

        self.intro_label = QLabel("Upload an image to detect concealed objects.")
        self.intro_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.intro_label)


        self.preview_label = QLabel()
        layout.addWidget(self.preview_label)

        self.detect_button = QPushButton("Detect")
        self.detect_button.clicked.connect(self.detect_objects)
        layout.addWidget(self.detect_button)

        self.save_button = QPushButton("Save Image")
        self.save_button.clicked.connect(self.save_image)
        layout.addWidget(self.save_button)

        self.setLayout(layout)

    def upload_image(self):
        file_dialog = QFileDialog(self)
        file_dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        file_dialog.setNameFilter("Images (*.png *.xpm *.jpg *.jpeg *.bmp *.tiff)")
        if file_dialog.exec():
            self.image_path = file_dialog.selectedFiles()[0]
            self.image = open_image(self.image_path)
            pixmap = pil_to_pixmap(self.image)
            self.preview_label.setPixmap(pixmap)
            self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def detect_objects(self):
        try:
            # Predict with the YOLO model
            results = ensemble_predictions(self.models, self.image_path)
            boxes, scores, labels = results

            # Annotate and display the image
            image = Image.open(self.image_path).convert('RGBA')
            draw = ImageDraw.Draw(image)

            # Define class names
            class_names = ['HUMAN', 'GUN', 'KITCHEN_KNIFE', 'SCISSORS', 'METAL_DAGGER', 'CERAMIC_KNIFE', 'WATER_BOTTLE',
                           'KEY_CHAIN', 'CELL_PHONE', 'CIGARETTE_LIGHTER', 'LEATHER_WALLET', 'UNKNOWN']
            # Try to load font, fallback to default if not available
            try:
                font = ImageFont.truetype("arial.ttf", 10)
            except (OSError, IOError):
                font = ImageFont.load_default()

            for box, score, label in zip(boxes, scores, labels):
                x1, y1, x2, y2 = box.tolist()  # Extract box coordinates
                conf = score.item()  # Confidence score
                class_id = int(label.item())  # Class index

                # Map class index to class name
                class_name = class_names[class_id]

                # Create the label
                label_text = f"{class_name}: {conf:.2f}"
                draw.rectangle([x1, y1, x2, y2], outline="red", width=1)
                draw.text((x1, y1 - 10), label_text, fill="red", font=font)

            # Display the annotated image
            # Convert the PIL image to QPixmap
            qt_image = ImageQt(image)
            pixmap = QPixmap.fromImage(qt_image)
            # Display the QPixmap in the QLabel
            self.preview_label.setPixmap(pixmap)
            self.preview_label.setScaledContents(False)
            self.an_img = image
        except Exception as e:
            print(f"Error during detection: {e}")

    def save_image(self):
        try:
            if hasattr(self, 'an_img') and self.an_img is not None:
                save_dialog = SaveDialog(self)
                if save_dialog.exec():
                    save_path = save_dialog.get_save_path()
                    save_format = save_dialog.get_save_format()

                    if save_path and save_format:
                        # Ensure the file extension matches the chosen format
                        if not save_path.lower().endswith(f".{save_format.lower()}"):
                            save_path += f".{save_format.lower()}"

                        # Convert RGBA to RGB if saving as JPEG
                        if save_format.upper() == "JPEG" and self.an_img.mode == "RGBA":
                            rgb_image = self.an_img.convert("RGB")
                            rgb_image.save(save_path, format=save_format.upper())
                        else:
                            self.an_img.save(save_path, format=save_format.upper())

                        print(f"Annotated image saved as {save_path}")
            else:
                print("No annotated image to save.")
        except Exception as e:
            print(f"Error during save: {e}")


class SaveDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Save Image")
        self.setGeometry(200, 200, 400, 200)

        layout = QFormLayout()

        self.save_path_line_edit = QLineEdit(self)
        self.save_format_combo = QComboBox(self)
        self.save_format_combo.addItems(["PNG", "JPEG", "BMP"])

        layout.addRow("Save Path:", self.save_path_line_edit)
        layout.addRow("Format:", self.save_format_combo)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.setLayout(layout)

    def get_save_path(self):
        return self.save_path_line_edit.text()

    def get_save_format(self):
        return self.save_format_combo.currentText()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
