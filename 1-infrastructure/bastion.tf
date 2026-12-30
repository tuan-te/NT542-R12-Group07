# ==============================================================================
# bastion.tf - Bastion Host (public) tách riêng khỏi Scanner (private)
# Scanner nằm trong tools_subnet (10.0.2.0/24), không có IP công khai.
# Chạy: terraform apply -var "admin_cidr=<IP_cong_khai_cua_ban>/32"
# ==============================================================================

variable "admin_cidr" {
  description = "IP cong khai cua quan tri vien, dang x.x.x.x/32"
  type        = string
}

resource "aws_subnet" "tools_subnet" {
  vpc_id            = aws_vpc.cis_vpc.id
  cidr_block        = "10.0.2.0/24"
  availability_zone = "us-east-1a"
  tags              = { Name = "Private-Subnet-Scanner" }
}

resource "aws_route_table_association" "private_assoc_tools" {
  subnet_id      = aws_subnet.tools_subnet.id
  route_table_id = aws_route_table.private_rt.id
}

resource "aws_security_group" "bastion_sg" {
  name        = "bastion-sg"
  description = "Bastion chi cho phep SSH tu IP quan tri vien"
  vpc_id      = aws_vpc.cis_vpc.id

  ingress {
    description = "SSH tu IP quan tri vien"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.admin_cidr]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "bastion" {
  ami                    = data.aws_ami.ubuntu_24.id
  instance_type          = "t3.micro"
  key_name               = aws_key_pair.deployer.key_name
  subnet_id              = aws_subnet.public_subnet.id
  private_ip             = "10.0.1.10"
  vpc_security_group_ids = [aws_security_group.bastion_sg.id]
  tags                   = { Name = "EC2-Bastion" }
}

resource "aws_eip" "bastion_eip" {
  instance   = aws_instance.bastion.id
  domain     = "vpc"
  depends_on = [aws_internet_gateway.igw]
}

output "bastion_public_ip" {
  description = "Public IP (Elastic IP) cua Bastion Host"
  value       = aws_eip.bastion_eip.public_ip
}
